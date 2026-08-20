#!/bin/sh
# 質量閘門：lint -> 型別檢查 -> 測試。第一個紅就停。
set -e

echo "== ruff (lint) =="
ruff check src tests

echo "== mypy (型別檢查) =="
mypy

echo "== pytest (測試) =="
pytest -q

echo "== verify.sh: ALL GREEN =="
