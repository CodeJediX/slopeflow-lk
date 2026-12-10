import time
import os
import sys
import tracemalloc
import asyncio
from typing import List, Dict, Any
from httpx import AsyncClient, ASGITransport

from backend.app.main import app
from tests.qa_suite.case_generator import generate_1000_test_cases

async def execute_test_suite() -> Dict[str, Any]:
    cases = generate_1000_test_cases()
    results = []
    
    transport = ASGITransport(app=app)
    
    tracemalloc.start()
    suite_start = time.perf_counter()
    
    passed_count = 0
    failed_count = 0
    error_log = []
    category_metrics = {
        "normal_usage": {"passed": 0, "failed": 0, "latencies": []},
        "boundary_values": {"passed": 0, "failed": 0, "latencies": []},
        "malformed_data": {"passed": 0, "failed": 0, "latencies": []},
        "stress_adversarial": {"passed": 0, "failed": 0, "latencies": []}
    }
    
    async with AsyncClient(transport=transport, base_url="http://test", timeout=10.0) as client:
        for idx, tc in enumerate(cases):
            cat = tc["category"]
            c_type = tc["type"]
            payload = tc["payload"]
            
            t0 = time.perf_counter()
            status = "PASS"
            err_msg = None
            status_code = None
            
            try:
                if c_type == "reading_post":
                    resp = await client.post("/api/readings", json=payload)
                    status_code = resp.status_code
                    # Evaluation of expected outcome:
                    if cat == "normal_usage":
                        if status_code != 200:
                            status = "FAIL"
                            err_msg = f"Expected HTTP 200 for normal reading, got {status_code}: {resp.text}"
                    elif cat == "boundary_values":
                        # If distance < 0.0 (e.g. -0.0001), schema validation correctly rejects with 422
                        if payload.get("distance_cm", 0.0) < 0.0:
                            if status_code != 422:
                                status = "FAIL"
                                err_msg = f"Expected HTTP 422 for negative boundary distance, got {status_code}: {resp.text}"
                        else:
                            if status_code != 200:
                                status = "FAIL"
                                err_msg = f"Expected HTTP 200 for boundary reading, got {status_code}: {resp.text}"
                    elif cat == "malformed_data":
                        # Malformed data should be cleanly caught with HTTP 422 Unprocessable Entity
                        if status_code != 422:
                            status = "FAIL"
                            err_msg = f"Expected HTTP 422 validation error for malformed payload, got {status_code}: {resp.text}"
                    elif cat == "stress_adversarial":
                        if status_code not in [200, 422]:
                            status = "FAIL"
                            err_msg = f"Unhandled status code {status_code}: {resp.text}"

                elif c_type == "ask_post":
                    resp = await client.post("/api/ask", data=payload)
                    status_code = resp.status_code
                    if status_code != 200:
                        status = "FAIL"
                        err_msg = f"Ask endpoint failed with {status_code}: {resp.text}"

                elif c_type == "config_post":
                    resp = await client.post("/api/config", json=payload)
                    status_code = resp.status_code
                    if status_code not in [200, 422]:
                        status = "FAIL"
                        err_msg = f"Config update unexpected code {status_code}: {resp.text}"

                elif c_type == "frame_post":
                    files = {"file": (payload["filename"], payload["bytes"], "image/jpeg")}
                    resp = await client.post("/api/frames", files=files)
                    status_code = resp.status_code
                    if status_code not in [200, 400, 422]:
                        status = "FAIL"
                        err_msg = f"Frame upload unexpected code {status_code}: {resp.text}"

            except Exception as ex:
                status = "FAIL"
                err_msg = f"Unhandled Exception {type(ex).__name__}: {str(ex)}"
                status_code = 500

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            category_metrics[cat]["latencies"].append(elapsed_ms)

            if status == "PASS":
                passed_count += 1
                category_metrics[cat]["passed"] += 1
            else:
                failed_count += 1
                category_metrics[cat]["failed"] += 1
                error_log.append({
                    "id": tc["id"],
                    "category": cat,
                    "type": c_type,
                    "payload": str(payload)[:80],
                    "status_code": status_code,
                    "error": err_msg
                })

            results.append({
                "id": tc["id"],
                "category": cat,
                "status": status,
                "latency_ms": elapsed_ms,
                "status_code": status_code,
                "error": err_msg
            })

    total_time_s = time.perf_counter() - suite_start
    current_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    all_latencies = [r["latency_ms"] for r in results]
    avg_latency = sum(all_latencies) / len(all_latencies) if all_latencies else 0.0

    return {
        "total_cases": len(cases),
        "passed": passed_count,
        "failed": failed_count,
        "pass_rate_percent": round((passed_count / len(cases)) * 100, 2),
        "total_duration_s": round(total_time_s, 3),
        "avg_latency_ms": round(avg_latency, 3),
        "peak_memory_mb": round(peak_mem / (1024 * 1024), 2),
        "category_metrics": category_metrics,
        "error_log": error_log,
        "results": results
    }

if __name__ == "__main__":
    report = asyncio.run(execute_test_suite())
    print("=" * 60)
    print(" 1,000 TEST CASES EXECUTION COMPLETE")
    print("=" * 60)
    print(f"Total Cases:     {report['total_cases']}")
    print(f"Passed:          {report['passed']}")
    print(f"Failed:          {report['failed']}")
    print(f"Pass Rate:       {report['pass_rate_percent']}%")
    print(f"Total Duration:  {report['total_duration_s']}s")
    print(f"Avg Latency:     {report['avg_latency_ms']}ms")
    print(f"Peak Memory:     {report['peak_memory_mb']}MB")
    print("=" * 60)
    if report['failed'] > 0:
        print(f"Sample Errors ({min(5, len(report['error_log']))} of {len(report['error_log'])}):")
        for err in report['error_log'][:5]:
            print(f" - [{err['id']}] [{err['category']}] {err['error']}")
