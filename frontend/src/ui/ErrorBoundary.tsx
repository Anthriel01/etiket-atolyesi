import { Component, type ReactNode } from "react";

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="mx-auto max-w-[60ch] px-6 py-16">
        <h1 className="text-xl font-semibold">Bu ekran beklenmedik biçimde durdu</h1>
        <p className="mt-2 text-muted">Kaydedilmiş işlerin yerinde. Sayfayı yenileyince kaldığın yerden devam edersin.</p>
        <p className="mt-2 text-[13px] text-muted">{this.state.error.message}</p>
        <button className="btn mt-4" onClick={() => location.reload()}>
          Sayfayı yenile
        </button>
      </div>
    );
  }
}
