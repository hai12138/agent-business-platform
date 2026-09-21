import { baseline } from "./baseline";

export function App() {
  return (
    <main className="shell">
      <p className="eyebrow">{baseline.phase}</p>
      <h1>Agent业务产出平台</h1>
      <p>{baseline.scope} 已建立。业务功能尚未开始。</p>
    </main>
  );
}
