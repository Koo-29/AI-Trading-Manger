import { HeaderBar } from './components/HeaderBar';
import { JsonInspectorDrawer } from './components/JsonInspectorDrawer';
import { PlaybookSidebar } from './components/PlaybookSidebar';
import { TopologyCanvas } from './components/TopologyCanvas';
import { useTradingDashboard } from './hooks/useTradingDashboard';

export interface AppProps {
  readonly className?: string;
}

export function App({ className = '' }: AppProps): JSX.Element {
  const {
    metrics,
    playbook,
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
        onPushTelegram={pushPlaybookToTelegram}
        onRunPremarket={runPremarketPipeline}
      />

      <main className="flex-1 flex flex-col lg:flex-row min-h-0 overflow-hidden">
        {/* Left 55%: Minimalist SVG-Connected Node Pipeline + Slide-Up Detail Drawer */}
        <section className="w-full lg:w-[55%] flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
          <TopologyCanvas
            metrics={metrics}
            playbook={playbook}
            schedulerStatus={schedulerStatus}
            selectedNode={selectedNode}
            onSelectNode={selectNode}
          />
          <JsonInspectorDrawer
            selectedNode={selectedNode}
            isOpen={inspectorOpen}
            metrics={metrics}
            payloads={playbook.nodePayloads}
            onClose={toggleInspector}
          />
        </section>

        {/* Right 45%: Enlarged Core Execution Playbook (Independent Scroll) */}
        <PlaybookSidebar metrics={metrics} playbook={playbook} />
      </main>
    </div>
  );
}

export default App;
