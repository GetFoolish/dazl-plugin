"""Fetching a web address that came from a researcher or from a page, safely. Used by checkproof, readpage and sitecontacts.

Such an address is not trusted. Only http and https are opened. The host is looked up and every address it has must be
a public one: not this machine, not a private or link-local network (which is where a cloud keeps its credentials, at
169.254.169.254), not an unspecified, multicast or reserved address. The connection is then made to the address that
was checked, so a name cannot give a different answer the second time, and every redirect goes through the same check
because it opens a connection of its own. How much is read, and for how long, stays with the caller."""
import http.client, ipaddress, socket, urllib.error, urllib.parse, urllib.request

class Refused(Exception):
    """The address is not one this service fetches."""

_EMBEDS_V4 = [ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"), ipaddress.ip_network("2002::/16"), ipaddress.ip_network("2001::/32")]

def public(address):
    """True for an address anyone on the internet can reach, and nothing else."""
    try:
        ip = ipaddress.ip_address(str(address).split("%")[0])
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif any(ip in net for net in _EMBEDS_V4):
            return False   # forms that carry another address inside them
    return bool(ip.is_global) and not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified)

PORTS = (80, 443, 8080, 8443)   # where web pages are served; any other port is some other service

def checked_addresses(host, port):
    """Every address this host has, after each one was found public: the addresses that may be connected to."""
    host = (host or "").strip().strip("[]").rstrip(".")
    if not host:
        raise Refused("no host")
    try:
        literal = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        literal = None
    if literal is None:
        try:
            socket.inet_aton(host)
        except (OSError, UnicodeError):
            pass
        else:
            raise Refused("a host written as a number, not as a name or a plain address")
    try:
        found = [i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError) as e:
        raise Refused(f"the host could not be looked up ({type(e).__name__})")
    if not found or not all(public(a) for a in found):
        raise Refused("the host is not at a public address")
    return list(dict.fromkeys(found))

def checked_address(host, port):
    """The first of them: for a caller that makes one connection of its own."""
    return checked_addresses(host, port)[0]

def refusal(url):
    """Why this address is not fetched, or None when it may be. Looks the host up."""
    try:
        u = urllib.parse.urlsplit(str(url).strip())
        if u.scheme.lower() not in ("http", "https"):
            return "only http and https addresses are read"
        port = u.port if u.port is not None else (443 if u.scheme.lower() == "https" else 80)
        if port not in PORTS:
            return "only the usual web ports are read"
        checked_addresses(u.hostname, port)
    except Refused as e:
        return str(e)
    except ValueError:
        return "not a web address"
    return None

def _connect(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, **_):
    host, port = address[0], address[1]
    if port not in PORTS:
        raise Refused("only the usual web ports are read")
    failed = None
    for ip in checked_addresses(host, port):   # each one checked; the next is tried when one does not answer
        try:
            return socket.create_connection((ip, port), timeout, source_address)
        except OSError as e:
            failed = e
    raise failed

class _Plain(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _connect

class _Secure(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _connect

class _Http(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_Plain, req)

class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Secure, req)

class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        why = refusal(newurl)
        if why:
            raise Refused(f"redirect not followed: {why}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _opener():
    o = urllib.request.OpenerDirector()   # built by hand: no file, ftp or data handlers, and no proxy taken from the environment
    for h in (urllib.request.UnknownHandler(), urllib.request.HTTPDefaultErrorHandler(), _Redirects(), urllib.request.HTTPErrorProcessor(), _Http(), _Https()):
        o.add_handler(h)
    return o

def open(request, timeout=20):
    """urllib.request.urlopen for an untrusted address: raises Refused instead of fetching what it must not."""
    url = request.full_url if isinstance(request, urllib.request.Request) else request
    why = refusal(url)
    if why:
        raise Refused(why)
    try:
        return _opener().open(request, timeout=timeout)
    except urllib.error.URLError as e:
        if isinstance(e.reason, Refused):   # a refusal at connect time, or at a redirect, arrives wrapped
            raise e.reason
        raise
