import argparse
import json
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory

from service import Service, create_http_server, initialize_sample
from storage import Database, json_text
from tests.test_day import running_http


def equal(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


def exchange(port, method, path, payload=None, status=200):
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
        body = None if payload is None else json_text(payload).encode("utf-8")
        client.request(method, path, body=body, headers={"Content-Type": "application/json"})
        response = client.getresponse()
        actual = response.status
        data = json.loads(response.read())
    print(json_text({"method": method, "path": path, "request": payload,
                     "status": actual, "response": data}), flush=True)
    if status is not None:
        equal(actual, status)
    return actual, data


def field_points(manifest):
    first, second = manifest["cards"][:2]

    def point(card, station, seq, position, at_ms, previous_seq):
        return {"batch_id": manifest["batch_id"], "station": station, "seq": seq,
                "run_id": card["run_id"], "operation_id": station + str(seq),
                "point_id": card["checkpoints"][position], "at_ms": at_ms,
                "previous_seq": previous_seq}

    return {
        "A1": point(first, "A", 1, 0, 1000, None),
        "A2": point(second, "A", 2, 0, 1100, None),
        "A3": point(first, "A", 3, 2, 10000, 1),
        "A4": point(second, "A", 4, 2, 10100, 2),
        "B1": point(first, "B", 1, 1, 5000, 1),
        "B2": point(second, "B", 2, 1, 6500, 2),
    }


def submit_point(port, request):
    _, receipt = exchange(port, "POST", "/field-points", request)
    equal(receipt, request)


def brief(manifest, identity, a_seq, b_seq):
    return {"brief_id": identity, "batch_id": manifest["batch_id"],
            "seals": {"A": a_seq, "B": b_seq}}


def first_row(manifest):
    first = manifest["cards"][0]
    return {"run_id": first["run_id"], "runner_id": first["runner_id"], "rank": 1,
            "net_ms": 9000, "operation_ids": ["A1", "B1", "A3"]}


def check_gap(path, manifest, points):
    request = brief(manifest, "gap", 3, 1)
    with running_http(Service(Database(path))) as port:
        for slot in ("A3", "A1", "B1"):
            submit_point(port, points[slot])
        _, pending = exchange(port, "POST", "/briefs", request, status=202)
        equal(pending["missing_station_slots"], ["A2"])
    with running_http(Service(Database(path))) as port:
        exchange(port, "POST", "/briefs", brief(manifest, "gap", 3, 0), status=409)
        submit_point(port, points["A3"])
        exchange(port, "POST", "/field-points", {**points["A3"], "at_ms": 10001}, status=409)
        exchange(port, "POST", "/field-points", {**points["A3"], "operation_id": "another"}, status=409)
        submit_point(port, points["A2"])
        _, signed = exchange(port, "POST", "/briefs", request)
        equal(signed["brief_id"], request["brief_id"])
        equal(signed["batch_id"], request["batch_id"])
        equal(signed["seals"], request["seals"])
        equal(signed["cut"], {"A": 3, "B": 1})
        equal(signed["rows"], [first_row(manifest)])
        for slot in ("B2", "A4"):
            submit_point(port, points[slot])
    with running_http(Service(Database(path))) as port:
        equal(exchange(port, "GET", "/briefs/gap")[1], signed)
        equal(exchange(port, "POST", "/briefs", request)[1], signed)
    return signed["policy"]


def check_split(path, manifest, points, policy):
    request = brief(manifest, "split", 3, 0)
    with running_http(Service(Database(path))) as port:
        for slot in ("A3", "A1", "A2"):
            submit_point(port, points[slot])
        if policy == "upper_bound":
            _, signed = exchange(port, "POST", "/briefs", request)
            equal(signed["cut"], {"A": 2, "B": 0})
            equal(signed["rows"], [])
            submit_point(port, points["B1"])
            equal(exchange(port, "GET", "/briefs/split")[1], signed)
        else:
            equal(policy, "sealed_facts")
            _, pending = exchange(port, "POST", "/briefs", request, status=202)
            equal(pending["missing_station_slots"], ["B1"])
            submit_point(port, points["B1"])
            _, signed = exchange(port, "POST", "/briefs", request)
            equal(signed["cut"], {"A": 3, "B": 1})
            equal(signed["rows"], [first_row(manifest)])
        equal(signed["policy"], policy)
        equal(signed["seals"], request["seals"])


def check_conflict(path, manifest, points):
    other_boundary = {**points["B1"], "run_id": points["A2"]["run_id"], "previous_seq": 2}
    with running_http(Service(Database(path))) as port:
        for point in (points["A3"], points["A1"], points["A2"], other_boundary):
            submit_point(port, point)
        exchange(port, "POST", "/briefs", brief(manifest, "conflict", 3, 1), status=409)


def check_briefs():
    with TemporaryDirectory(prefix="riverbend-briefs-") as directory:
        root = Path(directory)
        gap_path = root / "gap.sqlite3"
        manifest = initialize_sample(Database(gap_path))
        policy = check_gap(gap_path, manifest, field_points(manifest))
        for case in ("split", "conflict"):
            path = root / (case + ".sqlite3")
            manifest = initialize_sample(Database(path))
            points = field_points(manifest)
            if case == "split":
                check_split(path, manifest, points, policy)
            else:
                check_conflict(path, manifest, points)


def serve_sample(host, port):
    with TemporaryDirectory(prefix="riverbend-preview-") as directory:
        database = Database(Path(directory) / "race.sqlite3")
        initialize_sample(database)
        with create_http_server(Service(database), (host, port)) as server:
            print(f"Listening on http://{host}:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                return


def main():
    parser = argparse.ArgumentParser(description="Riverbend race brief scenarios")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    server = commands.add_parser("serve")
    server.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    server.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if args.command == "check":
        check_briefs()
    else:
        serve_sample(args.host, args.port)


if __name__ == "__main__":
    main()
