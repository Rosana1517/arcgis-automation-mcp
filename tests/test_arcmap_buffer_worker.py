from arcgis_automation.arcmap_buffer_worker import execute_request


class FakeArcPy:
    def __init__(self, exists=False, fails=False):
        self.exists, self.fails, self.calls = exists, fails, []
    def Exists(self, path):
        return self.exists
    def Buffer_analysis(self, source, output, distance):
        self.calls.append((source, output, distance))
        if self.fails:
            raise RuntimeError("gp failed")


def _request(arguments):
    return {"run_id": "r", "payload": {"tool_id": "buffer", "arguments": arguments}}


def test_buffer_worker_runs_only_whitelisted_buffer_and_emits_events():
    arcpy = FakeArcPy()
    events = execute_request(_request({"input_layer": "roads", "output_path": "out", "distance": {"value": 500, "unit": "meter"}}), arcpy)
    assert [event["event_type"] for event in events] == ["ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert arcpy.calls == [("roads", "out", "500 meter")]


def test_buffer_worker_rejects_existing_output_without_running_arcpy():
    arcpy = FakeArcPy(exists=True)
    events = execute_request(_request({"input_layer": "roads", "output_path": "out", "distance": {"value": 1, "unit": "meter"}}), arcpy)
    assert events[-1]["payload"]["status"] == "failed"
    assert arcpy.calls == []
