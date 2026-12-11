"""A bounded curl option parser independent of argument ordering."""
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from simulator.cli.parser import CommandError


@dataclass
class Request:
    url: str = ""
    method: str = "GET"
    verbose: bool = False
    insecure: bool = False
    headers: dict = field(default_factory=dict)


def parse_curl(arguments):
    request = Request()
    index = 0
    options = True

    def header(value):
        name, separator, content = value.partition(":")
        if not separator or not name.strip():
            raise CommandError("curl header requires Name: value")
        if "\r" in value or "\n" in value:
            raise CommandError("curl header must be one line")
        request.headers[name.strip().lower()] = content.strip()

    while index < len(arguments):
        token = arguments[index]
        index += 1
        if options and token == "--":
            options = False
            continue
        if options and token.startswith("--"):
            option, equals, value = token.partition("=")
            if option in ("--header","--request"):
                if not equals:
                    if index == len(arguments):
                        raise CommandError("missing curl option value")
                    value = arguments[index]
                    index += 1
                if option == "--header":
                    header(value)
                else:
                    request.method = value.upper()
            elif equals:
                raise CommandError("unsupported curl option")
            elif option == "--head":
                request.method = "HEAD"
            elif option == "--verbose":
                request.verbose = True
            elif option == "--insecure":
                request.insecure = True
            else:
                raise CommandError("unsupported curl option " + option)
            continue
        if options and token.startswith("-") and token != "-":
            cluster = token[1:]
            while cluster:
                flag, cluster = cluster[0], cluster[1:]
                if flag == "I":
                    request.method = "HEAD"
                elif flag == "v":
                    request.verbose = True
                elif flag == "k":
                    request.insecure = True
                elif flag in ("H","X"):
                    if cluster:
                        value, cluster = cluster, ""
                    elif index < len(arguments):
                        value = arguments[index]
                        index += 1
                    else:
                        raise CommandError("missing curl option value")
                    if flag == "H":
                        header(value)
                    else:
                        request.method = value.upper()
                else:
                    raise CommandError("unsupported curl option -" + flag)
            continue
        if request.url:
            raise CommandError("simulated curl accepts one URL")
        request.url = token
    if not request.url:
        raise CommandError("curl requires a URL")
    if request.method not in ("GET","HEAD"):
        raise CommandError("simulated curl supports GET and HEAD")
    try:
        parsed = urlsplit(request.url if "://" in request.url else "http://" + request.url)
        if parsed.scheme not in ("http","https") or not parsed.hostname:
            raise ValueError()
        if parsed.port == 0:
            raise ValueError()
    except ValueError as error:
        raise CommandError("curl requires an HTTP or HTTPS URL") from error
    return request


def render_response(request, response):
    """Render modeled HTTP data, with synthetic transport diagnostics if requested."""
    if response.get("error"):
        return "curl: " + response["error"]
    body = response["body"]
    headers = response_headers(response)
    output = ""
    if request.verbose:
        output += "* Simulator modeled HTTP exchange\n> " + request.method + " " + response["uri"] + " HTTP/1.1\n"
        output += "> Host: " + response["host"] + "\n"
        output += "".join("< " + line + "\n" for line in headers.splitlines())
    if request.method == "HEAD":
        output += headers + "\r\n"
    else:
        output += body
    return output


def response_headers(response):
    status = response["status"]
    reason = {200:"OK",404:"Not Found",503:"Service Unavailable"}.get(status,"")
    return f"HTTP/1.1 {status} {reason}\r\nContent-Type: text/plain\r\nContent-Length: {len(response['body'].encode())}\r\n"
