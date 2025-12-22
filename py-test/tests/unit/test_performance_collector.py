"""
Unit tests for PerformanceCollector

Comprehensive test coverage matching TypeScript implementation.
"""

import time

import pytest

from src.performance import (
    MODEL_PRICING,
    PerformanceCollector,
    PerformanceMetric,
    PerformanceSLO,
    TokenUsage,
)


class TestBasicMetricRecording:
    """Test basic metric recording functionality"""

    def test_start_and_end_request(self):
        """Test basic request tracking"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        time.sleep(0.01)

        handle.end(usage=TokenUsage(
            input_tokens=100,
            output_tokens=50,
            model='llama3.1:8b'
        ))

        metrics = collector.get_metrics()
        assert len(metrics) == 1
        assert metrics[0].input_tokens == 100
        assert metrics[0].output_tokens == 50
        assert metrics[0].total_tokens == 150
        assert metrics[0].latency is not None
        assert metrics[0].latency > 0
        assert metrics[0].success is True

    def test_assign_unique_request_ids(self):
        """Test that request IDs are unique"""
        collector = PerformanceCollector()

        handle1 = collector.start_request()
        handle2 = collector.start_request()
        handle3 = collector.start_request()

        handle1.end()
        handle2.end()
        handle3.end()

        metrics = collector.get_metrics()
        ids = [m.request_id for m in metrics]

        assert len(set(ids)) == 3
        assert ids[0] != ids[1]
        assert ids[1] != ids[2]

    def test_record_successful_requests(self):
        """Test recording successful requests"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end(usage=TokenUsage(
            input_tokens=100,
            output_tokens=50,
            model='llama3.1:8b'
        ))

        metrics = collector.get_metrics()
        assert metrics[0].success is True
        assert metrics[0].error is None

    def test_record_failed_requests_with_error(self):
        """Test error tracking"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end(error="Connection timeout")

        metrics = collector.get_metrics()
        assert len(metrics) == 1
        assert metrics[0].success is False
        assert metrics[0].error == "Connection timeout"

    def test_manually_record_complete_metrics(self):
        """Test manually recording complete metrics"""
        collector = PerformanceCollector()

        metric = PerformanceMetric(
            request_id='manual_1',
            start_time=time.monotonic() * 1000 - 1000,
            end_time=time.monotonic() * 1000,
            latency=1000,
            input_tokens=75,
            output_tokens=40,
            total_tokens=115,
            model='llama3.1:8b',
            cost=0,
            success=True
        )

        collector.record_metric(metric)

        metrics = collector.get_metrics()
        assert len(metrics) == 1
        assert metrics[0].request_id == 'manual_1'
        assert metrics[0].latency == 1000


class TestLatencyStatistics:
    """Test latency tracking and statistics"""

    def test_calculate_mean_latency(self):
        """Test mean latency calculation"""
        collector = PerformanceCollector()
        latencies = [100, 200, 300, 400, 500]

        for latency in latencies:
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{latency}',
                start_time=time.monotonic() * 1000 - latency,
                end_time=time.monotonic() * 1000,
                latency=latency,
                success=True
            ))

        report = collector.generate_report()
        assert report.mean_latency == 300

    def test_calculate_percentiles(self):
        """Test percentile calculations"""
        collector = PerformanceCollector()

        for i in range(1, 101):
            latency = i * 10
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{i}',
                start_time=time.monotonic() * 1000 - latency,
                end_time=time.monotonic() * 1000,
                latency=latency,
                success=True
            ))

        report = collector.generate_report()

        assert 500 <= report.median_latency <= 510
        assert 950 <= report.p95_latency <= 960
        assert 990 <= report.p99_latency <= 1000

    def test_track_min_max_latency(self):
        """Test min and max latency tracking"""
        collector = PerformanceCollector()
        latencies = [50, 1500, 200, 3000, 100]

        for latency in latencies:
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{latency}',
                start_time=time.monotonic() * 1000 - latency,
                end_time=time.monotonic() * 1000,
                latency=latency,
                success=True
            ))

        report = collector.generate_report()
        assert report.min_latency == 50
        assert report.max_latency == 3000

    def test_calculate_standard_deviation(self):
        """Test standard deviation for identical values"""
        collector = PerformanceCollector()

        for i in range(10):
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{i}',
                start_time=time.monotonic() * 1000 - 500,
                end_time=time.monotonic() * 1000,
                latency=500,
                success=True
            ))

        report = collector.generate_report()
        assert report.std_deviation == 0


class TestTokenUsageAndCost:
    """Test token usage and cost calculation"""

    def test_track_token_usage(self):
        """Test token usage tracking"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end(usage=TokenUsage(
            input_tokens=150,
            output_tokens=75,
            model='llama3.1:8b'
        ))

        metrics = collector.get_metrics()
        assert metrics[0].input_tokens == 150
        assert metrics[0].output_tokens == 75
        assert metrics[0].total_tokens == 225

    def test_cost_calculation_local_models(self):
        """Test cost calculation for local models (free)"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end(usage=TokenUsage(
            input_tokens=1000,
            output_tokens=500,
            model='llama3.1:8b'
        ))

        metrics = collector.get_metrics()
        assert metrics[0].cost == 0

    def test_cost_calculation_commercial_models(self):
        """Test cost calculation for commercial models"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end(usage=TokenUsage(
            input_tokens=1_000_000,
            output_tokens=500_000,
            model='gpt-4'
        ))

        metrics = collector.get_metrics()
        pricing = MODEL_PRICING['gpt-4']

        expected_cost = (1_000_000 / 1_000_000) * pricing['input'] + \
                        (500_000 / 1_000_000) * pricing['output']

        assert abs(metrics[0].cost - expected_cost) < 0.01

    def test_aggregate_token_usage(self):
        """Test aggregating token usage across requests"""
        collector = PerformanceCollector()

        for _ in range(5):
            handle = collector.start_request()
            handle.end(usage=TokenUsage(
                input_tokens=100,
                output_tokens=50,
                model='llama3.1:8b'
            ))

        report = collector.generate_report()
        assert report.total_input_tokens == 500
        assert report.total_output_tokens == 250
        assert report.total_tokens == 750
        assert report.mean_input_tokens == 100
        assert report.mean_output_tokens == 50


class TestReportGeneration:
    """Test report generation"""

    def test_generate_comprehensive_report(self):
        """Test comprehensive performance report"""
        collector = PerformanceCollector()

        for i in range(1, 11):
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{i}',
                start_time=time.monotonic() * 1000 - (i * 100),
                end_time=time.monotonic() * 1000,
                latency=i * 100,
                input_tokens=50 * i,
                output_tokens=25 * i,
                total_tokens=75 * i,
                model='llama3.1:8b',
                cost=0,
                success=True
            ))

        report = collector.generate_report()

        assert report.total_requests == 10
        assert report.successful_requests == 10
        assert report.failed_requests == 0
        assert report.error_rate == 0

        assert report.mean_latency == 550
        assert report.total_input_tokens == 2750
        assert report.total_output_tokens == 1375
        assert report.total_cost == 0

    def test_generate_formatted_text_report(self):
        """Test formatted report text"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        time.sleep(0.001)
        handle.end(usage=TokenUsage(
            input_tokens=100,
            output_tokens=50,
            model='llama3.1:8b'
        ))

        text = collector.generate_report_text()

        assert 'Performance Report' in text
        assert 'Total: 1' in text
        assert 'Successful: 1' in text
        assert 'Latency (ms):' in text
        assert 'Tokens:' in text
        assert 'Cost:' in text
        assert 'Throughput:' in text

    def test_calculate_throughput_metrics(self):
        """Test throughput calculation"""
        collector = PerformanceCollector()
        start_time = time.monotonic() * 1000 - 5000

        for i in range(10):
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{i}',
                start_time=start_time + (i * 500),
                end_time=start_time + (i * 500) + 100,
                latency=100,
                input_tokens=50,
                output_tokens=25,
                total_tokens=75,
                model='llama3.1:8b',
                cost=0,
                success=True
            ))

        report = collector.generate_report()

        assert 2.0 < report.requests_per_second < 2.5
        assert 150 < report.tokens_per_second < 200


class TestSLOCompliance:
    """Test SLO compliance checking"""

    def test_slo_check_passing(self):
        """Test SLO check that passes"""
        collector = PerformanceCollector()

        for _ in range(100):
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{_}',
                start_time=time.monotonic() * 1000 - 100,
                end_time=time.monotonic() * 1000,
                latency=100 + (_ % 100),
                input_tokens=50,
                output_tokens=25,
                model='llama3.1:8b',
                cost=0,
                success=True
            ))

        slo = PerformanceSLO(
            max_p95_latency=500,
            max_p99_latency=1000,
            max_error_rate=0.01
        )

        result = collector.check_slo(slo)
        assert result.passed is True
        assert len(result.violations) == 0

    def test_slo_fails_on_p95_latency(self):
        """Test SLO fails when P95 latency exceeds threshold"""
        collector = PerformanceCollector()

        for i in range(100):
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{i}',
                start_time=time.monotonic() * 1000 - 3000,
                end_time=time.monotonic() * 1000,
                latency=3000,
                success=True
            ))

        slo = PerformanceSLO(
            max_p95_latency=2000,
            max_p99_latency=5000,
            max_error_rate=0.01
        )

        result = collector.check_slo(slo)
        assert result.passed is False
        assert len(result.violations) > 0
        assert 'P95 latency' in result.violations[0]
        assert 'exceeds SLO' in result.violations[0]

    def test_slo_fails_on_error_rate(self):
        """Test SLO fails when error rate exceeds threshold"""
        collector = PerformanceCollector()

        for i in range(95):
            collector.record_metric(PerformanceMetric(
                request_id=f'success_{i}',
                start_time=time.monotonic() * 1000 - 100,
                end_time=time.monotonic() * 1000,
                latency=100,
                success=True
            ))

        for i in range(5):
            collector.record_metric(PerformanceMetric(
                request_id=f'fail_{i}',
                start_time=time.monotonic() * 1000 - 100,
                end_time=time.monotonic() * 1000,
                latency=100,
                success=False,
                error='Timeout'
            ))

        slo = PerformanceSLO(
            max_p95_latency=1000,
            max_p99_latency=2000,
            max_error_rate=0.01
        )

        result = collector.check_slo(slo)
        assert result.passed is False
        assert any('Error rate' in v for v in result.violations)

    def test_slo_checks_throughput(self):
        """Test SLO checks throughput if specified"""
        collector = PerformanceCollector()
        start_time = time.monotonic() * 1000 - 10000

        for i in range(5):
            collector.record_metric(PerformanceMetric(
                request_id=f'req_{i}',
                start_time=start_time + (i * 2000),
                end_time=start_time + (i * 2000) + 100,
                latency=100,
                success=True
            ))

        slo = PerformanceSLO(
            max_p95_latency=1000,
            max_p99_latency=2000,
            max_error_rate=0.05,
            min_throughput=1.0
        )

        result = collector.check_slo(slo)
        assert result.passed is False
        assert any('Throughput' in v for v in result.violations)

    def test_slo_checks_cost_per_request(self):
        """Test SLO checks cost per request if specified"""
        collector = PerformanceCollector()

        for i in range(10):
            handle = collector.start_request()
            handle.end(usage=TokenUsage(
                input_tokens=100_000,
                output_tokens=50_000,
                model='gpt-4'
            ))

        slo = PerformanceSLO(
            max_p95_latency=10000,
            max_p99_latency=20000,
            max_error_rate=0.1,
            max_cost_per_request=0.01
        )

        result = collector.check_slo(slo)
        assert result.passed is False
        assert any('cost' in v.lower() for v in result.violations)


class TestEdgeCases:
    """Test edge cases"""

    def test_single_request(self):
        """Test handling single request"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end(usage=TokenUsage(
            input_tokens=50,
            output_tokens=25,
            model='llama3.1:8b'
        ))

        report = collector.generate_report()
        assert report.total_requests == 1
        assert report.mean_latency == report.median_latency
        assert report.std_deviation == 0

    def test_error_on_no_metrics(self):
        """Test error when generating report with no metrics"""
        collector = PerformanceCollector()

        with pytest.raises(ValueError, match='No metrics recorded'):
            collector.generate_report()

    def test_error_on_active_requests(self):
        """Test error when generating report with active requests"""
        collector = PerformanceCollector()

        collector.start_request()  # Don't end this request

        with pytest.raises(ValueError, match='Cannot generate report with active requests'):
            collector.generate_report()

    def test_requests_without_token_usage(self):
        """Test handling requests without token usage"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end()

        metrics = collector.get_metrics()
        assert metrics[0].input_tokens is None
        assert metrics[0].output_tokens is None
        assert metrics[0].cost is None

    def test_clear_metrics(self):
        """Test clearing all metrics"""
        collector = PerformanceCollector()

        handle1 = collector.start_request()
        handle2 = collector.start_request()
        handle1.end()
        handle2.end()

        assert len(collector.get_metrics()) == 2

        collector.clear()

        assert len(collector.get_metrics()) == 0

    def test_unknown_model_returns_zero_cost(self):
        """Test unknown model returns zero cost"""
        collector = PerformanceCollector()

        handle = collector.start_request()
        handle.end(usage=TokenUsage(
            input_tokens=1000,
            output_tokens=500,
            model='unknown-model-xyz'
        ))

        metrics = collector.get_metrics()
        assert metrics[0].cost == 0.0

    def test_request_not_found_raises_error(self):
        """Test ending unknown request raises error"""
        collector = PerformanceCollector()

        with pytest.raises(ValueError, match='Request .* not found'):
            collector._end_request('nonexistent_id')


class TestFilteringAndQueries:
    """Test filtering and query methods"""

    def test_filter_by_success_status(self):
        """Test filtering metrics by success status"""
        collector = PerformanceCollector()

        for _ in range(3):
            handle = collector.start_request()
            handle.end(usage=TokenUsage(
                input_tokens=50,
                output_tokens=25,
                model='llama3.1:8b'
            ))

        for _ in range(2):
            handle = collector.start_request()
            handle.end(error="Error")

        successful = collector.get_metrics_by_status(True)
        failed = collector.get_metrics_by_status(False)

        assert len(successful) == 3
        assert len(failed) == 2

    def test_filter_by_model(self):
        """Test filtering metrics by model"""
        collector = PerformanceCollector()

        handle1 = collector.start_request()
        handle1.end(usage=TokenUsage(input_tokens=50, output_tokens=25, model='llama3.1:8b'))

        handle2 = collector.start_request()
        handle2.end(usage=TokenUsage(input_tokens=50, output_tokens=25, model='llama3.2:latest'))

        handle3 = collector.start_request()
        handle3.end(usage=TokenUsage(input_tokens=50, output_tokens=25, model='llama3.1:8b'))

        llama31 = collector.get_metrics_by_model('llama3.1:8b')
        llama32 = collector.get_metrics_by_model('llama3.2:latest')

        assert len(llama31) == 2
        assert len(llama32) == 1

    def test_get_metrics_returns_copy(self):
        """Test get_metrics returns a copy (immutable)"""
        collector = PerformanceCollector()

        for _ in range(5):
            handle = collector.start_request()
            handle.end()

        all_metrics = collector.get_metrics()
        assert len(all_metrics) == 5

        all_metrics.pop()
        assert len(collector.get_metrics()) == 5


class TestModelPricing:
    """Test model pricing configuration"""

    def test_model_pricing_includes_local_models(self):
        """Test local models have zero pricing"""
        assert MODEL_PRICING['llama3.1:8b']['input'] == 0
        assert MODEL_PRICING['llama3.1:8b']['output'] == 0
        assert MODEL_PRICING['mistral:7b']['input'] == 0
        assert MODEL_PRICING['mistral:7b']['output'] == 0

    def test_model_pricing_includes_commercial_models(self):
        """Test commercial models have non-zero pricing"""
        assert MODEL_PRICING['gpt-4']['input'] > 0
        assert MODEL_PRICING['gpt-4']['output'] > 0
        assert MODEL_PRICING['claude-3-opus']['input'] > 0
        assert MODEL_PRICING['claude-3-opus']['output'] > 0
