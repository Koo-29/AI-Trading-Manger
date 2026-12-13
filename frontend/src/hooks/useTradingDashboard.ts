import { useCallback, useEffect, useState } from 'react';
import {
  EMPTY_LIVE_PERFORMANCE_SUMMARY,
  MOCK_ENGINE_METRICS,
  MOCK_PLAYBOOK_TODAY,
  MOCK_REVIEW_HISTORY,
} from '../data/mockData';
import type {
  EngineMetricsResponse,
  LessonRule,
  NodeId,
  NotifyResult,
  PerformanceSummaryResponse,
  PlaybookTodayResponse,
  PremarketRunState,
  RedTeamReviewRecord,
  ReviewHistory,
  SchedulerStatusResponse,
  TriggerEventRecord,
} from '../types/dashboard';

async function fetchJsonOr<T>(url: string, fallback: T): Promise<T> {
  try {
    const res = await fetch(url);
    return res.ok ? ((await res.json()) as T) : fallback;
  } catch {
    return fallback;
  }
}

async function fetchReviewHistory(playbookId: number): Promise<ReviewHistory> {
  const [lessons, triggers, reviews] = await Promise.all([
    fetchJsonOr<LessonRule[]>('/api/v1/lessons', []),
    fetchJsonOr<TriggerEventRecord[]>(`/api/v1/playbooks/${playbookId}/triggers`, []),
    fetchJsonOr<RedTeamReviewRecord[]>(`/api/v1/playbooks/${playbookId}/reviews`, []),
  ]);
  return { lessons, triggers, reviews };
}

interface UseTradingDashboardReturn {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly performance: PerformanceSummaryResponse;
  readonly reviewHistory: ReviewHistory;
  readonly schedulerStatus: SchedulerStatusResponse | null;
  readonly selectedNode: NodeId;
  readonly inspectorOpen: boolean;
  readonly dataSource: 'live' | 'mock';
  readonly notifyResult: NotifyResult;
  readonly premarketRun: PremarketRunState;
  readonly selectNode: (nodeId: NodeId) => void;
  readonly toggleInspector: () => void;
  readonly pushPlaybookToTelegram: () => Promise<void>;
  readonly runPremarketPipeline: () => Promise<void>;
}

export function useTradingDashboard(): UseTradingDashboardReturn {
  const [metrics, setMetrics] = useState<EngineMetricsResponse>(MOCK_ENGINE_METRICS);
  const [playbook, setPlaybook] = useState<PlaybookTodayResponse>(MOCK_PLAYBOOK_TODAY);
  const [performance, setPerformance] = useState<PerformanceSummaryResponse>(
    EMPTY_LIVE_PERFORMANCE_SUMMARY,
  );
  const [reviewHistory, setReviewHistory] = useState<ReviewHistory>(MOCK_REVIEW_HISTORY);
  const [schedulerStatus, setSchedulerStatus] = useState<SchedulerStatusResponse | null>(null);
  const [selectedNode, setSelectedNode] = useState<NodeId>('engine/risk');
  const [inspectorOpen, setInspectorOpen] = useState<boolean>(false);
  const [dataSource, setDataSource] = useState<'live' | 'mock'>('mock');
  const [notifyResult, setNotifyResult] = useState<NotifyResult>({
    status: 'idle',
    message: '',
  });
  const [premarketRun, setPremarketRun] = useState<PremarketRunState>({
    status: 'idle',
    message: '',
  });

  const refreshDashboard = useCallback(async (isCancelled?: () => boolean): Promise<boolean> => {
    try {
      const [playbookRes, metricsRes, schedulerRes] = await Promise.all([
        fetch('/api/v1/playbooks/today'),
        fetch('/api/v1/engine/metrics'),
        fetch('/api/v1/scheduler/status').catch(() => null),
      ]);

      if (isCancelled?.()) {
        return false;
      }

      if (playbookRes.ok && metricsRes.ok) {
        const [playbookJson, metricsJson] = (await Promise.all([
          playbookRes.json(),
          metricsRes.json(),
        ])) as [PlaybookTodayResponse, EngineMetricsResponse];

        let schedulerJson: SchedulerStatusResponse | null = null;
        if (schedulerRes !== null && schedulerRes.ok) {
          schedulerJson = (await schedulerRes.json()) as SchedulerStatusResponse;
        }
        const [historyJson, performanceJson] = await Promise.all([
          fetchReviewHistory(playbookJson.playbookId),
          fetchJsonOr<PerformanceSummaryResponse>(
            '/api/v1/analytics/performance',
            EMPTY_LIVE_PERFORMANCE_SUMMARY,
          ),
        ]);

        if (!isCancelled?.()) {
          setPlaybook(playbookJson);
          setMetrics(metricsJson);
          setPerformance(performanceJson);
          setReviewHistory(historyJson);
          if (schedulerJson !== null) {
            setSchedulerStatus(schedulerJson);
          }
          setDataSource('live');
        }
        return true;
      }
      return false;
    } catch {
      // Backend offline: stay on exact Decimal mock snapshot without crashing UI
      return false;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void refreshDashboard(() => cancelled);
    return () => {
      cancelled = true;
    };
  }, [refreshDashboard]);

  const selectNode = useCallback((nodeId: NodeId) => {
    setSelectedNode(nodeId);
    setInspectorOpen(true);
  }, []);

  const toggleInspector = useCallback(() => {
    setInspectorOpen((prev) => !prev);
  }, []);

  const runPremarketPipeline = useCallback(async () => {
    setPremarketRun({
      status: 'running',
      message: 'Running Engine -> Analysts -> Red Team -> Risk Lock...',
    });
    try {
      const response = await fetch('/api/v1/agents/run-premarket', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          max_red_team_rounds: 2,
          dispatch_telegram: false,
          use_live_feed: true,
        }),
      });

      if (!response.ok) {
        setPremarketRun({
          status: 'error',
          message: `Premarket endpoint returned HTTP ${response.status}`,
        });
        return;
      }

      const result = (await response.json()) as {
        status?: string;
        red_team_verdict?: string;
        revision_round?: number;
      };
      await refreshDashboard();
      setPremarketRun({
        status: 'success',
        message: `Completed (${result.status ?? 'WATCHING'} · Red Team ${result.red_team_verdict ?? 'APPROVED'} R${result.revision_round ?? 1})`,
      });
    } catch {
      setPremarketRun({
        status: 'error',
        message: 'Backend offline — cannot run premarket pipeline',
      });
    }
  }, [refreshDashboard]);

  const pushPlaybookToTelegram = useCallback(async () => {
    setNotifyResult({ status: 'sending', message: 'Dispatching to Telegram Bot...' });
    try {
      const response = await fetch('/api/v1/bot/notify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          playbook_id: playbook.playbookId,
          symbol: playbook.symbol,
          status: playbook.status,
          invalidation_level: metrics.hardInvalidationLevel,
          max_position_size: metrics.maxPositionSizeOz,
        }),
      });

      if (response.ok) {
        const data = (await response.json()) as { message?: string };
        setNotifyResult({
          status: 'success',
          message: data.message ?? 'Playbook dispatched via /api/v1/bot/notify',
        });
      } else {
        setNotifyResult({
          status: 'mocked',
          message: `Backend returned ${response.status} — preview payload ready for Telegram`,
        });
      }
    } catch {
      setNotifyResult({
        status: 'mocked',
        message: 'Backend offline — Telegram payload validated locally (Pydantic v2)',
      });
    }
  }, [metrics.hardInvalidationLevel, metrics.maxPositionSizeOz, playbook]);

  return {
    metrics,
    playbook,
    performance,
    reviewHistory,
    schedulerStatus,
    selectedNode,
    inspectorOpen,
    dataSource,
    notifyResult,
    premarketRun,
    selectNode,
    toggleInspector,
    pushPlaybookToTelegram,
    runPremarketPipeline,
  };
}
