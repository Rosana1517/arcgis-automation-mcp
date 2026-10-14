# -*- coding: utf-8 -*-
"""Runner 包裝腳本模板（從 runner.py 拆出維持 300 行上限）。

_build_runner_script() 產出的腳本會在 ArcMap 的 Python 2.7 子行程裡執行：
讀取 payload_path（JSON）、執行 code、寫入 result_path（JSON）。
腳本內容本身是 Python 2/3 相容、不含先進特性的字串模板——這個模組只負責
組出那個字串，子程序管理邏輯留在他處的 runner.py。
"""
from __future__ import annotations


def _build_runner_script() -> str:
    """生成在 ArcMap Python 中執行的包裝腳本。

    讀取 payload_path（JSON），執行 code，寫入 result_path（JSON）。
    Python 2/3 相容，不含任何先進特性。
    """
    return r"""
import os, sys, json, io, traceback

payload_path = sys.argv[1]
result_path = sys.argv[2]

payload = json.loads(io.open(payload_path, 'r', encoding='utf-8').read())
# inject unicode_literals so \uXXXX literals (non-ASCII paths) decode as unicode
code = u"from __future__ import unicode_literals\n" + payload['code']

stdout_buf = io.StringIO()
stderr_buf = io.StringIO()
namespace = {
    '__name__': '__main__',
    '__file__': os.path.join(os.path.dirname(payload_path), 'user_code.py'),
    '__arcgis_mcp_result__': None,
}

def set_result(value):
    namespace['__arcgis_mcp_result__'] = value

namespace['set_result'] = set_result

error = None
status = 'success'

try:
    import arcpy  # type: ignore
    namespace['arcpy'] = arcpy
    os.environ['ARCGIS_MCP_WORKSPACE'] = payload.get('workspace', '') or ''
    exec(compile(code, namespace['__file__'], 'exec'), namespace, namespace)
except Exception as exc:  # noqa
    status = 'error'
    # Extract exception message safely in Python 2/3.
    # ArcPy error messages on Windows zh-TW/zh-CN use the system ANSI codepage
    # (e.g. GBK/BIG5), not UTF-8.  Try UTF-8 first, then fall back to the
    # system encoding; use str(exc) instead of %-formatting with unicode prefix
    # to avoid UnicodeEncodeError on Py2.7 when error text contains non-ASCII.
    try:
        exc_msg_bytes = str(exc)
    except Exception:
        exc_msg_bytes = b""
    exc_msg = None
    for enc in ("utf-8", "mbcs", "gbk", "big5", "cp950", "latin-1"):
        try:
            exc_msg = exc_msg_bytes.decode(enc)
            break
        except (UnicodeDecodeError, LookupError, AttributeError):
            continue
    if exc_msg is None:
        exc_msg = repr(exc)
    error = {
        'type': exc.__class__.__name__,
        'message': exc_msg,
        'traceback': traceback.format_exc(),
    }

result = {
    'status': status,
    'stdout': stdout_buf.getvalue(),
    'stderr': stderr_buf.getvalue(),
    'data': namespace.get('__arcgis_mcp_result__'),
    'error': error,
}

out_dir = os.path.dirname(result_path)
if out_dir and not os.path.isdir(out_dir):
    os.makedirs(out_dir)
with open(result_path, 'wb') as f:
    f.write(json.dumps(result, ensure_ascii=False, indent=2, default=str).encode('utf-8'))
sys.exit(0 if status == 'success' else 1)
"""
