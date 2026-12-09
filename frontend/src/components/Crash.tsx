import { Component, type ErrorInfo, type ReactNode } from 'react';
import { TriangleAlert } from 'lucide-react';
import { Notice } from './ui';

type Props = {
  children: ReactNode;
  /** What stopped, in the words of the message: "Esta página", "O painel". */
  what: string;
  /** When this changes (another page, another tab) the part gets a fresh start. */
  resetKey?: string;
};

type State = { error: Error | null };

/** Keeps one broken part of the interface from taking the whole window with it. */
export class Crash extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Lazulify:', error, info.componentStack);
  }

  componentDidUpdate(previous: Props) {
    if (this.state.error && previous.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="crash" role="alert">
        <Notice
          icon={TriangleAlert}
          title={`${this.props.what} parou de funcionar`}
          action={
            <>
              <button type="button" className="btn" onClick={() => this.setState({ error: null })}>
                Tentar de novo
              </button>
              <button type="button" className="btn btn-quiet" onClick={() => window.location.reload()}>
                Recarregar o Lazulify
              </button>
            </>
          }
        >
          Foi um erro do Lazulify, não seu. A música continua tocando e o resto da janela segue funcionando.
        </Notice>
      </div>
    );
  }
}
