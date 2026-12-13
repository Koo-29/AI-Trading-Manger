import { useState } from 'react';
import { AnalyticsReviewView } from './components/AnalyticsReviewView';
import { CompactStatusBar } from './components/CompactStatusBar';
import { HeaderBar } from './components/HeaderBar';
import { HorizontalPipeline } from './components/HorizontalPipeline';
import { JsonInspectorDrawer } from './components/JsonInspectorDrawer';
import { PlaybookWorkspace } from './components/PlaybookWorkspace';
import { useTradingDashboard } from './hooks/useTradingDashboard';
import type { WorkspaceMode } from './types/dashboard';

export interface AppProps {
  readonly className?: string;
}

export function App({ className = '' }: AppProps): JSX.Element {
  const [mode, setMode] = useState<WorkspaceMode>('command');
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

  return (
    <div className={`h-screen flex flex-col overflow-hidden bg-canvas text-ink-primary ${className}`}>
      <HeaderBar
        metrics={metrics}
        playbook={playbook}
        dataSource={dataSource}
        notifyResult={notifyResult}
        premarketRun={premarketRun}
        mode={mode}
        onModeChange={setMode}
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
        <main className="flex-1 flex flex-col min-h-0 overflow-hidden">
          {mode === 'command' ? (
            <HorizontalPipeline
              metrics={metrics}
              playbook={playbook}
              schedulerStatus={schedulerStatus}
              premarketRun={premarketRun}
              selectedNode={selectedNode}
              inspectorOpen={inspectorOpen}
              onSelectNode={selectNode}
            />
          ) : (
            <CompactStatusBar
              metrics={metrics}
              playbook={playbook}
              schedulerStatus={schedulerStatus}
              premarketRun={premarketRun}
              onSelectNode={selectNode}
            />
          )}

          <PlaybookWorkspace
            metrics={metrics}
            playbook={playbook}
            fullHeight={mode === 'execution'}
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
