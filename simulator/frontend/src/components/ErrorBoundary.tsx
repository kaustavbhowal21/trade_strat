import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
}

interface State {
  errorMessage: string | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { errorMessage: null };

  static getDerivedStateFromError(error: Error): State {
    return { errorMessage: error.message || 'Unexpected rendering error' };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('UI ErrorBoundary caught:', error, info);
  }

  render() {
    if (this.state.errorMessage) {
      return (
        <div style={{ padding: '1.5rem', maxWidth: '720px', margin: '2rem auto' }}>
          <div className="status-banner error" role="alert">
            <strong>Error:</strong>
            <span>{this.state.errorMessage}</span>
            <button
              type="button"
              className="btn"
              style={{ marginInlineStart: 'auto' }}
              onClick={() => window.location.reload()}
            >
              Reload Page
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
