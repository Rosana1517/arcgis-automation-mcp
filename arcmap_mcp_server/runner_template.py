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
# CAVEAT (real machine, ArcMap 10.4.1 / Py2.7, 2026-10-18): arcpy.da.*Cursor
# requires a *byte str* dataset path. A unicode path raises
# RuntimeError: cannot open '<path>'. Because the line below makes every string
# literal unicode, payload code that feeds a literal path to da.SearchCursor /
# UpdateCursor / InsertCursor must call .encode('ascii') (8.3 short path) or
# .encode('mbcs') first. arcpy.ListFields / Describe / Exists accept unicode.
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

def _text(value):
    # Coerce Py2 byte str to unicode so json.dumps(ensure_ascii=False) cannot
    # choke. 2026-10-15 real-machine evidence: traceback.format_exc() returns a
    # byte str containing the (non-ASCII) Chinese project path; json.dumps then
    # attempted an implicit utf-8 decode, raised UnicodeDecodeError, and the
    # result file was truncated to zero bytes by open(...,'wb') -- so the parent
    # only saw "Expecting value: line 1 column 1 (char 0)" and the real worker
    # error was completely masked (the repo path is Chinese, so every worker
    # error was masked). This harness must stay ASCII-only (see
    # test_runner_injects_unicode_literals_and_script_is_ascii), hence the
    # English comment.
    if isinstance(value, bytes):
        for enc in ("utf-8", "mbcs", "gbk", "big5", "cp950", "latin-1"):
            try:
                return value.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return value.decode("utf-8", "replace")
    if isinstance(value, dict):
        return dict((_text(k), _text(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return [_text(v) for v in value]
    return value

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
    # (e.g. GBK/BIG5), not UTF-8.  _text() tries common encodings in order.
    try:
        exc_msg = _text(str(exc))
    except Exception:
        exc_msg = repr(exc)
    error = {
        'type': exc.__class__.__name__,
        'message': exc_msg,
        'traceback': _text(traceback.format_exc()),
    }

result = _text({
    'status': status,
    'stdout': stdout_buf.getvalue(),
    'stderr': stderr_buf.getvalue(),
    'data': namespace.get('__arcgis_mcp_result__'),
    'error': error,
})

out_dir = os.path.dirname(result_path)
if out_dir and not os.path.isdir(out_dir):
    os.makedirs(out_dir)
with open(result_path, 'wb') as f:
    f.write(json.dumps(result, ensure_ascii=False, indent=2, default=str).encode('utf-8'))
sys.exit(0 if status == 'success' else 1)
"""
