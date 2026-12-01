import { ErrorBoundary } from './components/shell/ErrorBoundary';
import { HubShell } from './components/shell/HubShell';

export function App() {
  return (
    <ErrorBoundary>
      <HubShell />
    </ErrorBoundary>
  );
}

export default App;
