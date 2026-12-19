#!/usr/bin/env python3
"""Локальный запуск расчёта и отчёта HouseMarket."""

import argparse
from pathlib import Path

from engine import load, save, write_result


def main():
    parser = argparse.ArgumentParser(description='Сравнение предложений частных домов')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('analyze', 'report', 'demo'):
        command = commands.add_parser(name)
        command.add_argument('--out', required=True, type=Path)
        if name != 'demo':
            command.add_argument('--case', required=True, type=Path)
        if name == 'report':
            command.add_argument('--result', required=True, type=Path)
    args = parser.parse_args()

    if args.command == 'analyze':
        write_result(load(args.case), args.out)
        print(args.out / 'result.json')
        return

    from report import render

    if args.command == 'report':
        print(render(load(args.case), load(args.result), args.out, args.case.resolve().parent))
        return

    from demo import make_case

    case = make_case()
    save(args.out / 'case.json', case)
    result = write_result(case, args.out)
    print(render(case, result, args.out / 'report.pdf', args.out))


if __name__ == '__main__':
    main()
