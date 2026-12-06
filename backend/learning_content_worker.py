"""Entry point for the independently deployed learning worker."""
import argparse
from functools import partial
import logging
import os
import time

from sqlalchemy.exc import OperationalError

from app import app
from extensions import db
from gemini_learning import GeminiConfig, GeminiLearning
from gemini_keyword_explanations import enrich_gemini_keyword
from gemini_learning_quota import GeminiDeferred, GeminiUnavailable
from keyword_document_index import index_document
from keyword_language_models import KeywordModels
from keyword_openai_worker import enrich_keyword, openai_configuration
from specialized_keyword_worker import process_vocabulary, schedule_indexed_scope
from learning_content_queue import claim, defer_job, finish, retry_failed
from learning_notebook_worker import process_notebook
from live_learning_transcripts import LIVE_CHECK_SECONDS, schedule_live_transcripts


LANES = {
    "files": {"file"},
    "vocabulary": {"class", "session", "keyword_explanation"},
    "notebook": {"notebook_class", "notebook_session"},
}


def run_one(handlers, *, prefer_recent=False, requested_explanations=False):
    job = claim(handlers, prefer_recent=prefer_recent, requested_explanations=requested_explanations)
    if job is None:
        return False
    try:
        handlers[job["kind"]](job)
    except GeminiDeferred as error:
        db.session.rollback()
        logging.warning("Learning %s waiting for Gemini (%s)",job["kind"],error.code)
        defer_job(job,error.until,error.code)
    except GeminiUnavailable as error:
        db.session.rollback()
        logging.warning("Gemini failed for learning %s (%s)",job["kind"],str(error))
        finish(job,str(error),retry=str(error) not in {
            "gemini_http_400","gemini_http_401","gemini_http_403","gemini_retry_limit",
            "gemini_source_disallowed","gemini_prompt_budget",
        })
    except Exception as error:
        db.session.rollback()
        logging.error("Learning %s job failed (%s)", job["kind"], type(error).__name__)
        finish(job, "worker_error")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    run = parser.add_mutually_exclusive_group()
    run.add_argument("--once", action="store_true")
    run.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--lane", choices=LANES, help="Run only this group of learning jobs.")
    args = parser.parse_args()
    models = KeywordModels()
    gemini = None
    if args.lane != "files":
        mode = os.getenv("LEARNING_AI_PROVIDER","").strip() or (
            "gemini" if os.getenv("GEMINI_FREE_TIER_CONFIRMED")=="1" else "qwen"
        )
        try:
            if mode not in {"qwen","gemini"}:
                raise ValueError("Invalid provider")
            if mode == "gemini":
                options = GeminiConfig.from_environment()
                if options is None:
                    raise ValueError("Free Tier is not confirmed")
                gemini = GeminiLearning(options)
        except ValueError:
            parser.error("Invalid learning provider configuration. See backend/GEMINI_LEARNING.md.")
        logging.basicConfig(level=logging.INFO,format="%(levelname)s %(message)s")
        logging.info("Learning provider=%s; model=%s; Qwen fallback=%s",mode,
                     gemini.config.model if gemini else os.getenv("SUMMARY_LLM_MODEL","qwen2.5:7b"),
                     bool(gemini and gemini.config.fallback))
        if gemini:
            with app.app_context():
                from schema_features import has_table
                if not has_table("gemini_learning_requests"):
                    parser.error("Gemini requires migration 018_gemini_learning_usage.sql.")
    vocabulary = partial(process_vocabulary, models=models, gemini=gemini)
    notebook = partial(process_notebook, models=models, gemini=gemini)
    handlers = {"file": partial(index_document, on_indexed=schedule_indexed_scope),
                "class": vocabulary, "session": vocabulary,
                "notebook_class": notebook, "notebook_session": notebook}
    if gemini:
        handlers["keyword_explanation"] = partial(enrich_gemini_keyword,provider=gemini)
    elif config := openai_configuration():
        handlers["keyword_explanation"] = partial(enrich_keyword, conf=config)
    if args.lane:
        handlers = {kind: handler for kind, handler in handlers.items() if kind in LANES[args.lane]}
    discover = partial(schedule_live_transcripts, handlers, gemini.config) if gemini else None
    with app.app_context():
        if args.retry_failed:
            print(f"Requeued {retry_failed(handlers)} failed job(s)")
            return
        if args.once:
            if discover:
                discover()
            while run_one(handlers,requested_explanations=gemini is not None):
                pass
            return
        poll(handlers, prioritize_new=args.lane in {"vocabulary", "notebook"}, discover=discover, requested_explanations=gemini is not None)


def poll(handlers, *, prioritize_new=False, discover=None, requested_explanations=False):
    next_live_check = 0
    retry_delay = 2
    prefer_recent = prioritize_new
    while True:
        try:
            now = time.monotonic()
            if discover and now >= next_live_check:
                discover()
                next_live_check = now + LIVE_CHECK_SECONDS
            processed = run_one(handlers, prefer_recent=prefer_recent,requested_explanations=requested_explanations)
        except OperationalError:
            logging.warning("Learning queue database unavailable; retrying in %s seconds", retry_delay)
            delay = retry_delay
            retry_delay = min(retry_delay * 2, 30)
        else:
            delay = 0.25 if processed else 2
            retry_delay = 2
            if processed and prioritize_new:
                prefer_recent = not prefer_recent
        finally:
            db.session.remove()
        time.sleep(delay)


if __name__ == "__main__":
    main()
