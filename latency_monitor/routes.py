from typing import cast

from flask import Response, jsonify, render_template

from .app_instance import get_app

app = get_app()


def _cached_results() -> tuple[dict[str, str], dict[str, str]]:
    """Read MTR and DIG output for every target in one Redis request."""
    keys = [f"{prefix}_{target}" for prefix in ("mtr", "dig") for target in app.targets]
    values = cast(list[bytes | None], app.redis.mget(keys))

    def decode(results: list[bytes | None]) -> dict[str, str]:
        return {
            target: (value.decode("utf-8") if value else "")
            for target, value in zip(app.targets, results)
        }

    split = len(app.targets)
    return decode(values[:split]), decode(values[split:])


@app.flask.route("/")
def index() -> tuple[str, int]:
    """Render the monitor dashboard with cached MTR and DIG output."""
    mtr_results, dig_results = _cached_results()
    return (
        render_template(
            "index.html",
            targets=app.targets,
            mtr_results=mtr_results,
            dig_results=dig_results,
        ),
        200,
    )


@app.flask.route("/json")
def json() -> tuple[Response, int]:
    """Return cached monitoring results as JSON."""
    mtr_results, dig_results = _cached_results()
    response = {
        "mtr": {
            "targets": app.targets,
            "command": "mtr -rwznc 10 [-6] <target>",
            "results": mtr_results,
        },
        "dig": {
            "targets": app.targets,
            "command": "dig google.com @<target>",
            "results": dig_results,
        },
    }
    return jsonify(response), 200


@app.flask.route("/trigger-mtr")
def trigger_mtr() -> tuple[Response, int]:
    """Queue an immediate MTR collection task."""
    result = app.celery.send_task("latency_monitor.mtr.run_mtr")
    return jsonify({"task_id": result.id}), 202


@app.flask.route("/trigger-dig")
def trigger_dig() -> tuple[Response, int]:
    """Queue an immediate DIG collection task."""
    result = app.celery.send_task("latency_monitor.dig.run_dig")
    return jsonify({"task_id": result.id}), 202
