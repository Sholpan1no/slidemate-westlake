"""Check the demo provider from the host terminal without printing credentials."""
import argparse
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=Path.home() / '.local/share/slidemate-demo/provider.json')
    parser.add_argument('--timeout', type=int, default=30)
    args = parser.parse_args()
    if not args.config.is_file():
        print('Provider configuration is missing.')
        return 1
    os.environ['PPT_CONFIG_PATH'] = str(args.config.resolve())
    if not 5 <= args.timeout <= 600:
        parser.error('--timeout must be between 5 and 600 seconds')
    os.environ['PPT_AI_MODE'] = 'operator'
    os.environ['SLIDEMATE_APP_TIMEOUT_SECONDS'] = str(args.timeout)
    from slidemate.app.practice.adapters import operator_provider
    from slidemate.llm.base import Request, Message, GenerationParams, ProviderError
    from slidemate.llm.retry import RetryPolicy
    try:
        provider = operator_provider()
        provider.provider.retry = RetryPolicy(max_attempts=1)
        provider.provider.timeout_s = args.timeout
        result = provider.complete(Request('Reply with OK.', (Message('user', 'Connection test.'),),
                                           GenerationParams(max_tokens=64)))
        if not result.text.strip():
            print('Provider returned an empty response. Check model/output settings.')
            return 1
        print('Live demo provider connection: OK')
        return 0
    except ProviderError as exc:
        print(f'Provider unavailable: kind={exc.kind}, HTTP status={exc.status}. Check campus/VPN connectivity and provider settings.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
