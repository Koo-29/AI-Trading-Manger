import { useCallback, useState } from 'react';
import { AnalyticsReviewView } from './components/AnalyticsReviewView';
import { CompactStatusBar } from './components/CompactStatusBar';
import { HeaderBar } from './components/HeaderBar';
import {
  DEFAULT_PIPELINE_HEIGHT,
  HorizontalPipeline,
  clampPipelineHeight,
} from './components/HorizontalPipeline';
import { JsonInspectorDrawer } from './components/JsonInspectorDrawer';
import { PlaybookWorkspace } from './components/PlaybookWorkspace';
import { useTradingDashboard } from './hooks/useTradingDashboard';
import type { WorkspaceMode } from './types/dashboard';

const STORAGE_HEIGHT_KEY = 'atm.pipelineHeight';
const STORAGE_COLLAPSED_KEY = 'atm.pipelineCollapsed';

function loadSavedPipelineHeight(): number {
  try {
    const raw = window.localStorage.getItem(STORAGE_HEIGHT_KEY);
    if (raw === null) {
      return DEFAULT_PIPELINE_HEIGHT;
    }
    return clampPipelineHeight(Number.parseInt(raw, 10));
  } catch {
    return DEFAULT_PIPELINE_HEIGHT;
  }
}

function loadSavedPipelineCollapsed(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_COLLAPSED_KEY) === 'true';
  } catch {
    return false;
  }
}

export interface AppProps {
  readonly className?: string;
}

export function App({ className = '' }: AppProps): JSX.Element {
  const [mode, setMode] = useState<WorkspaceMode>('command');
  const [pipelineHeight, setPipelineHeight] = useState<number>(() => loadSavedPipelineHeight());
  const [pipelineCollapsed, setPipelineCollapsed] = useState<boolean>(() =>
    loadSavedPipelineCollapsed(),
  );

  const handlePipelineHeightChange = useCallback((nextHeight: number) => {
    const clamped = clampPipelineHeight(nextHeight);
    setPipelineHeight(clamped);
    try {
      window.localStorage.setItem(STORAGE_HEIGHT_KEY, String(clamped));
    } catch {
      // Ignore storage quota / private mode failures
    }
  }, []);

  const setCollapsedAndPersist = useCallback((collapsed: boolean) => {
    setPipelineCollapsed(collapsed);
    try {
      window.localStorage.setItem(STORAGE_COLLAPSED_KEY, String(collapsed));
    } catch {
      // Ignore storage quota / private mode failures
    }
  }, []);

  const togglePipelineCollapsed = useCallback(() => {
    setPipelineCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(STORAGE_COLLAPSED_KEY, String(next));
      } catch {
        // Ignore storage quota / private mode failures
      }
      return next;
    });
  }, []);

  const {
    metrics,
    playbook,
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
  } = useTradingDashboard();

  const showExpandedPipeline = mode === 'command' && !pipelineCollapsed;

  return (
    <div className={`h-screen flex flex-col overflow-hidden bg-canvas text-ink-primary ${className}`}>
      <HeaderBar
        metrics={metrics}
        playbook={playbook}
        dataSource={dataSource}
        notifyResult={notifyResult}
        premarketRun={premarketRun}
        mode={mode}
        pipelineCollapsed={pipelineCollapsed}
        onModeChange={setMode}
        onTogglePipeline={togglePipelineCollapsed}
        onPushTelegram={pushPlaybookToTelegram}
        onRunPremarket={runPremarketPipeline}
      />

      {mode === 'analytics' ? (
        <main className="flex-1 flex flex-col min-h-0 overflow-hidden">
          <AnalyticsReviewView
            metrics={metrics}
            playbook={playbook}
            reviewHistory={reviewHistory}
          />
        </main>
      ) : (
        <main className="relative flex-1 flex flex-col min-h-0 overflow-hidden">
          {showExpandedPipeline ? (
            <HorizontalPipeline
              metrics={metrics}
              playbook={playbook}
              schedulerStatus={schedulerStatus}
              premarketRun={premarketRun}
              selectedNode={selectedNode}
              inspectorOpen={inspectorOpen}
              height={pipelineHeight}
              onHeightChange={handlePipelineHeightChange}
              onHidePipeline={() => setCollapsedAndPersist(true)}
              onSelectNode={selectNode}
            />
          ) : (
            <CompactStatusBar
              metrics={metrics}
              playbook={playbook}
              schedulerStatus={schedulerStatus}
              premarketRun={premarketRun}
              selectedNode={selectedNode}
              inspectorOpen={inspectorOpen}
              onSelectNode={selectNode}
              onShowPipeline={
                mode === 'command'
                  ? () => setCollapsedAndPersist(false)
                  : () => {
                      setMode('command');
                      setCollapsedAndPersist(false);
                    }
              }
            />
          )}

          <PlaybookWorkspace
            metrics={metrics}
            playbook={playbook}
            fullHeight={!showExpandedPipeline}
            inspectorOpen={inspectorOpen}
          />

          <JsonInspectorDrawer
            selectedNode={selectedNode}
            isOpen={inspectorOpen}
            metrics={metrics}
            payloads={playbook.nodePayloads}
            onClose={toggleInspector}
          />
        </main>
      )}
    </div>
  );
}

export default App;
