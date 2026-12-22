"""Behavioral tests for evidence links and phase separation, using synthetic records."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "scripts" / "check_lab_plan.py"
spec = importlib.util.spec_from_file_location("lab_plan", path)
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)


class GateTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        agents = []
        for name, other in zip("ABC", "BCA"):
            agents.append(dict(id=name, points="检查每组分母"+name, workflow="划分后训练"+name,
                               initial=name+".txt", challenge=other, reply="要求"+other+"核对分母",
                               exchange=name+"-response.txt"))
        inp = {}
        for name in ["original.txt", "template.doc", "style.md"] + [
                a[k] for a in agents for k in ("initial", "exchange")]:
            src = self.root/name
            src.write_text("fixture "+name, encoding="utf8")
            inp[name] = plan.digest(src)
        self.p = dict(lab="testing", report=True, total=5, inputs=inp, agents=agents,
                      originals=["original.txt"], revisions=["N"],
                      decision=dict(points="按实际数量判分", workflow="先查样本再分组，最后复算",
                                    unresolved=[], frozen="2026-12-01T12:00:00+08:00"),
                      steps=[dict(id="S", input="模拟数据", needs=[], action="运行 test.py",
                                  output="个数.csv", retry="按主键检验是否有重复")],
                      points=[dict(id="P", source="题目第一条", requirement="核对总量", kind="must",
                                   teacher=None, internal=5, step="S", check="从逐行记录汇总",
                                   pass_rule="数量相符", loss="不符零分", evidence="个数.csv",
                                   where="实验结果")],
                      template=dict(source="template.doc", basis="已查看同一课程指定版",
                                    sections=["实验结果"], style="style.md", fixed="标题楷体",
                                    body="宋体单倍", layout="按原始表格宽度"))
        self.p["points"][0]["pass"] = self.p["points"][0].pop("pass_rule")
        f = self.root/"results.txt"
        f.write_text("3 samples")
        out = dict(actual="3 条，复算误差为零", evidence=f.name, ok=True)
        self.r = dict(plan_sha256="frozen", started="2026-12-01T12:10:00+08:00",
                      items={"P": dict(out, where="报告第 2 页")}, evidence={f.name: plan.digest(f), "original.txt": inp["original.txt"]},
                      changes=[dict(out, id="N", before_evidence="original.txt", before="重复一行", change="去重", check="重新按键计数")],
                      formats={k: dict(out) for k in plan.STYLES})

    def check(self, *contains, stage="accept"):
        errors = plan.validate(self.p, self.root, stage, self.r, "frozen")
        for part in contains:
            self.assertIn(part, str(errors))
        if not contains:
            self.assertEqual(errors, [])

    def test_false_report_plan(self):
        self.p.update(report=False, template=None)
        self.check("requires a report", stage="report")
        self.check(stage="execute")

    def test_alias_or_duplicate(self):
        self.p["template"]["style"] = "./template.doc"
        self.p["inputs"]["./template.doc"] = self.p["inputs"]["template.doc"]
        self.check("unverified source")

    def test_whitespace(self):
        self.p["agents"][0].update(id="A ", challenge="A")
        self.check("whitespace")

    def test_remove_original(self):
        del self.p["inputs"]["original.txt"]
        self.check("originals")

    def test_minutes_substitution(self):
        self.p["template"].update(source="A.txt", style="B.txt")
        self.r["evidence"]["A.txt"] = self.p["inputs"]["A.txt"]
        self.r["items"]["P"]["evidence"] = "A.txt"
        self.check("unverified source", "invalid result evidence")

    def test_node_not_reported(self):
        self.r["changes"] = []
        self.check("missing or duplicate revision")

    def test_only_after_evidence(self):
        self.r["changes"][0]["before_evidence"] = "results.txt"
        self.check("before and after")

    def test_open_external(self):
        self.p["points"].append(dict(self.p["points"][0], id="X", kind="external", internal=0))
        self.r["items"]["X"] = dict(self.r["items"]["P"], ok=False)
        self.check("remaining")
        self.r["items"]["X"]["remaining"] = "等待教师书面说明"
        self.check()

    def test_negative_feedback(self):
        self.p.update(template=None, feedback="未反馈")
        self.check("feedback", stage="execute")

    def test_valid_record(self):
        self.check()

    def test_template_does_not_stop_independent_execution(self):
        self.p.pop("template")
        self.check("feedback", stage="execute")
        self.p["feedback"] = "已向用户说明查找范围与缺件"
        self.check(stage="execute")
        self.check("report blocked", stage="report")
        self.check("report blocked")

    def test_non_report_requires_meeting(self):
        self.p.update(report=False, template=None)
        self.check(stage="execute")
        self.p["agents"].pop()
        self.check("three", stage="execute")

    def test_role_recycling(self):
        self.p["agents"][1]["id"] = "A"
        self.check("duplicate", "three")

    def test_missing_process_or_peer(self):
        a = self.p["agents"][1]
        a.update(workflow="同意", challenge="B", exchange="A-response.txt")
        self.check("workflow", "peer", "duplicate initial")

    def test_rubric_without_actions(self):
        self.p["points"][0].update(check="正常", loss="", step="unknown")
        self.check("check", "loss", "unknown step", "uncovered")

    def test_dependency_sequence(self):
        self.p["steps"][0]["needs"] = ["S"]
        self.check("dependency")

    def test_unresolved_proposal(self):
        self.p["decision"].update(unresolved=["missing source"], points="")
        self.check("unresolved", "points")

    def test_protect_inputs(self):
        (self.root/"template.doc").write_text("changed")
        self.p["inputs"]["../outside"] = "bad"
        self.check("hash mismatch", "outside")

    def test_score_or_skip(self):
        self.p["points"][0].update(internal=4, skip="不容易做")
        self.check("cannot omit", "total")

    def test_unchosen_bonus(self):
        self.p["points"].append(dict(id="Q", kind="bonus", source="原题第二节",
                                     requirement="另一条选做路线", teacher=None,
                                     internal=0, skip="按题意二选一"))
        self.check()

    def test_missing_style(self):
        self.p["template"].update(body="", style="absent")
        self.check("body", "unverified source")

    def test_posthoc_or_stale(self):
        self.r.update(started="2026-11-30T14:00:00+08:00", plan_sha256="old")
        self.check("stale plan", "predates")

    def test_check_every_node(self):
        self.r["changes"][0].update(ok=False, actual="")
        self.r["formats"].pop("layout")
        self.r["items"].pop("P")
        self.check("change0", "layout", "missing or unexpected")

    def test_result_overwrite(self):
        (self.root/"results.txt").write_text("mismatch")
        self.check("hash mismatch")


if __name__ == "__main__":
    unittest.main()
