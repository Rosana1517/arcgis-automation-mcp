from arcgis_automation.result_finalizer import ResultFinalizer


def test_finalizer_promotes_success_and_cleans_unsuccessful_output(tmp_path):
    temp_root = tmp_path / "temp"
    temp_root.mkdir()
    finalizer = ResultFinalizer(temp_root)
    success_temp, output = temp_root / "success.tmp", tmp_path / "result.txt"
    success_temp.write_text("ok", encoding="utf-8")
    assert finalizer.finalize_success(success_temp, output).status == "promoted"
    assert output.read_text(encoding="utf-8") == "ok"
    failed_temp = temp_root / "failed.tmp"
    failed_temp.write_text("partial", encoding="utf-8")
    result = finalizer.finalize_unsuccessful([failed_temp])
    assert result.cleaned_count == 1
    assert not failed_temp.exists()
