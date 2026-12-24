"""Sequential, local-only release diagnostics and development benchmarks.

Run from research_agent/ in the configured environment. Results are kept in a
private temporary directory; stages never install packages or download models.
A successful run means the experiments ran, not that the model passed a quality
threshold or that the financial corpus is complete.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REQUIRED = ("NSE_RESEARCH_TCS_PDF", "NSE_RESEARCH_INFY_PDF", "NSE_DEMO_AUTHORIZATION",
            "EMBEDDING_MODEL", "RERANKER_MODEL")


def run_stage(directory, name, args, env, *, runner=subprocess.run):
    output = directory / (name + ".json")
    errors = directory / (name + ".stderr.txt")
    # Private directory by default; files opened exclusively and private.
    with output.open("x", encoding="utf-8") as out, errors.open("x", encoding="utf-8") as err:
        os.chmod(output, 0o600)
        os.chmod(errors, 0o600)
        result = runner([sys.executable, "-m", *args], env=env, stdout=out, stderr=err, check=False)
    try:
        payload = json.loads(output.read_text(encoding="utf-8"))
        valid = isinstance(payload, dict)
    except (ValueError, UnicodeError):
        payload, valid = {}, False
    return {"stage":name,"exit_code":result.returncode,"report_valid":valid}, payload


def run(directory, tag, *, answers=False, answer_limit=None, env=None, runner=subprocess.run):
    environment = dict(os.environ if env is None else env)
    missing = [k for k in REQUIRED if not environment.get(k, "").strip()]
    if missing:
        raise ValueError("Missing required environment variables: " + ", ".join(missing))
    environment.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                       HF_HUB_DISABLE_TELEMETRY="1", OLLAMA_HOST="127.0.0.1:11434",
                       PYTHONUNBUFFERED="1")
    environment.pop("OPENAI_API_KEY", None)
    stages = []

    def stage(name, args):
        print("Running " + name + "…", file=sys.stderr, flush=True)
        outcome, payload = run_stage(directory, name, args, environment, runner=runner)
        stages.append(outcome)
        return outcome["exit_code"] == 0 and outcome["report_valid"], payload

    ok, doctor = stage("doctor", ["tools.v1_doctor","--smoke","--method","reranked","--ollama-model",tag])
    # A valid structured model refusal/mismatch is a quality observation, not
    # a broken local runtime. Measure it rather than discarding the benchmark.
    checks = doctor.get("checks",{})
    decline_only = (
        stages[-1]["exit_code"] == 1 and stages[-1]["report_valid"]
        and doctor.get("status") == "failed"
        and checks.get("planning_smoke",{}).get("code") in
            ("model_declined_supported_question","model_plan_mismatch")
        and all(checks.get(k,{}).get("status")=="ok" for k in ("ollama","neural_smoke"))
        and all(checks.get(k) and all(v.get("status") in ("ok","optional_missing") for v in checks[k].values())
                for k in ("packages","pdfs","snapshots")))
    if not decline_only and (not ok or doctor.get("status") != "smoke_passed"):
        return {"status":"blocked_by_diagnostics","stages":stages}
    if decline_only:
        stages[-1]["planning_quality_smoke_failed"] = True
    ok, evaluation = stage("evaluation", ["tools.v1_demo","evaluate","--method","reranked","--ollama-model",tag])
    if not ok:
        return {"status":"evaluation_failed","stages":stages}
    arms = evaluation.get("retrieval", {})
    planner = evaluation.get("planner", {})
    if (not isinstance(arms, dict) or any(arms.get(a,{}).get("status") != "measured"
        for a in ("sparse","dense","hybrid","reranked")) or planner.get("status")!="measured"):
        return {"status":"incomplete_measurements","stages":stages}
    if answers:
        args = ["tools.v1_demo","answers","--method","reranked","--ollama-model",tag]
        if answer_limit is not None:
            args += ["--limit",str(answer_limit)]
        ok, answer = stage("answers",args)
        from tools.evaluate_v1_answers import ARMS
        if not ok:
            return {"status":"answer_experiment_failed","stages":stages}
        if any(answer.get("arms",{}).get(a,{}).get("status")!="measured" for a in ARMS):
            return {"status":"incomplete_answer_measurements","stages":stages}
    return {"status":"measurements_collected","stages":stages,
            "answer_comparison":"prefix" if answers and answer_limit is not None else "requested" if answers else "not_requested",
            "note":"Development results require review; no independent holdout, corpus-completeness or model-quality claim."}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ollama-model", choices=("qwen2.5:7b","qwen2.5:3b"),default="qwen2.5:7b")
    p.add_argument("--answers",action="store_true",help="Also run expensive LLM-only and context ablation arms")
    p.add_argument("--answer-limit",type=int,help="Explicit prefix smoke only; not a complete comparison")
    a=p.parse_args(argv)
    if a.answer_limit is not None and (not a.answers or not 1 <= a.answer_limit <= 28):
        p.error("--answer-limit requires --answers and a prefix from 1–28")
    directory=Path(tempfile.mkdtemp(prefix="nse-v1-local-check-"))
    try:
        result=run(directory,a.ollama_model,answers=a.answers,answer_limit=a.answer_limit)
    except (ValueError,OSError) as exc:
        p.error(str(exc))
    summary={"report_directory":str(directory),**result}
    with (directory/"summary.json").open("x",encoding="utf-8") as f:
        os.chmod(directory/"summary.json",0o600)
        json.dump(summary,f,indent=2)
    print(json.dumps(summary,indent=2))
    return 0 if result["status"]=="measurements_collected" else 1


if __name__ == "__main__":
    raise SystemExit(main())
