import { Component, type ReactNode } from "react";

/** A render error in one page shows a message here instead of blanking the whole app. Keyed by route in Shell, so
 *  moving to another page clears it. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="panel" role="alert" style={{ padding: 24 }}>
        <h2>This page could not be shown</h2>
        <p className="sub">Something in the data was not what the page expected. Reload to try again; nothing was changed.</p>
        <button type="button" className="btn" onClick={() => location.reload()}>Reload</button>
      </div>
    );
  }
}
