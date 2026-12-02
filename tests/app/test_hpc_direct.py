import unittest
from unittest.mock import patch
from urllib.request import ProxyHandler, Request

from slidemate.app.llm.hpc_direct import direct_opener


class DirectHPCTests(unittest.TestCase):
    def test_unrelated_endpoints_keep_their_transport(self):
        self.assertIsNone(direct_opener('https://example.com/v1'))

    def test_hpc_bypasses_proxy_and_keeps_hostname_with_source_binding(self):
        with patch.dict('os.environ', {'SLIDEMATE_SOURCE_ADDRESS': '192.0.2.10'}):
            with patch('slidemate.app.llm.hpc_direct.request.build_opener') as build:
                direct_opener('https://hpc-api.westlake.edu.cn/v1')
        proxy, handler, redirects = build.call_args.args
        self.assertIsInstance(proxy, ProxyHandler)
        self.assertEqual(proxy.proxies, {})
        with patch.object(handler, 'do_open') as send:
            handler.https_open(Request('https://hpc-api.westlake.edu.cn/v1/models'))
        connection = send.call_args.args[0]('hpc-api.westlake.edu.cn')
        self.assertEqual(connection.host, 'hpc-api.westlake.edu.cn')
        self.assertEqual(connection.source_address, ('192.0.2.10', 0))
        self.assertTrue(connection._context.check_hostname)
        self.assertIsNone(redirects.redirect_request(None, None, 302, '', {}, 'https://example.com'))
