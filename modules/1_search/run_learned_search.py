"""Run the integrated learned ranker from a portable local bundle."""
import argparse
import json
import sys

import torch

from learned_search.engine import SearchEngine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', required=True)
    parser.add_argument('--base-model', required=True)
    parser.add_argument('--query', required=True)
    args = parser.parse_args()
    torch.set_num_threads(4)
    engine = SearchEngine(args.bundle, args.base_model)
    print(json.dumps(engine.search(args.query), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
