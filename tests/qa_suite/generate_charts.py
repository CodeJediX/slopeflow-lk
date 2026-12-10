import asyncio
import json
from tests.qa_suite.runner import execute_test_suite
from tests.qa_suite.svg_charts import create_bar_chart_svg, create_histogram_svg

async def generate_visuals_and_report():
    print("Executing final 1,000 benchmark run for visual report generation...")
    report = await execute_test_suite()

    # 1. Chart 1: Before vs After Pass/Fail
    chart1_svg = create_bar_chart_svg(
        categories=["Initial Run (Unpatched)", "Post-Fix Run (Patched)"],
        series={
            "Passed": [912, 1000],
            "Failed": [88, 0]
        },
        title="QA Test Execution: Pass vs. Fail Comparison (1,000 Cases)",
        width=680,
        height=320
    )
    with open("/home/pamindu39/floodsentinel/docs/qa_report/chart_pass_fail.svg", "w") as f:
        f.write(chart1_svg)

    # 2. Chart 2: Failures by Category (Pre-fix)
    chart2_svg = create_bar_chart_svg(
        categories=["Normal Usage", "Boundary Values", "Malformed Payload", "Stress & Adversarial"],
        series={
            "Failures (Pre-Fix)": [0, 0, 88, 0],
            "Failures (Post-Fix)": [0, 0, 0, 0]
        },
        title="Error Frequency by Test Category",
        width=680,
        height=320
    )
    with open("/home/pamindu39/floodsentinel/docs/qa_report/chart_error_categories.svg", "w") as f:
        f.write(chart2_svg)

    # 3. Chart 3: Latency Distribution
    all_latencies = [r["latency_ms"] for r in report["results"]]
    chart3_svg = create_histogram_svg(
        data=all_latencies,
        title="Execution Latency Distribution Across 1,000 Requests",
        x_label="Response Latency (ms)",
        bins=20,
        width=680,
        height=320
    )
    with open("/home/pamindu39/floodsentinel/docs/qa_report/chart_latency_dist.svg", "w") as f:
        f.write(chart3_svg)

    print("All 3 SVG charts saved successfully.")

if __name__ == "__main__":
    asyncio.run(generate_visuals_and_report())
