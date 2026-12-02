"""Host-scoped direct campus transport; retain TLS hostname verification."""
import http.client
import os
import re
import subprocess
import sys
from urllib import request
from urllib.parse import urlsplit

HOST = 'hpc-api.westlake.edu.cn'


def direct_opener(base_url):
    if urlsplit(base_url).hostname != HOST:
        return None
    source = os.environ.get('SLIDEMATE_SOURCE_ADDRESS')
    if not source and sys.platform == 'darwin':
        try:
            result = subprocess.run(['/sbin/ifconfig', 'en0'], capture_output=True,
                                    text=True, timeout=3, check=False)
            match = re.search(r'^\s*inet (\d+\.\d+\.\d+\.\d+)\b', result.stdout, re.MULTILINE)
            source = match.group(1) if match else None
        except (OSError, subprocess.TimeoutExpired):
            pass

    class CampusHTTPS(request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(
                lambda host, **kwargs: http.client.HTTPSConnection(
                    host, source_address=(source, 0) if source else None, **kwargs),
                req, context=self._context)

    class NoRedirect(request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    # Only the configured HPC provider receives this opener. Other providers keep
    # their existing proxy routing; credentials are never redirected elsewhere.
    return request.build_opener(request.ProxyHandler({}), CampusHTTPS(), NoRedirect()).open
