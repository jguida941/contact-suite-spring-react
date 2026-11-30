import { useEffect, useState } from 'react';
import './App.css';

const labels = {
  tests: 'Tests', coverage: 'Line coverage', mutation: 'Mutation detection',
  spotbugs: 'SpotBugs', dependencyCheck: 'Dependency security',
};
const states = {
  passed: '✅ Passed', failed: '❌ Failed', skipped: '🟡 Skipped', cancelled: '⏹️ Cancelled',
  error: '❌ Report error', reported: 'ℹ️ Report available', unavailable: '⚪ Unavailable',
};
const severityDotColor = {
  critical: '#f87171', high: '#fb923c', medium: '#facc15', low: '#34d399',
};

function CheckStatus({ check }) {
  return <p className={`check-status ${check.state}`}>{states[check.state]}: {check.reason}</p>;
}

function StatCard({ label, value, detail, check, children }) {
  return (
    <div className="card">
      <div className="label">{label}</div>
      <div className="value">{value ?? states[check.state]}</div>
      {detail && <div className="detail">{detail}</div>}
      <CheckStatus check={check} />
      {children}
    </div>
  );
}

function App() {
  const [metrics, setMetrics] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    fetch('metrics.json', { cache: 'no-store', signal: controller.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`metrics.json returned HTTP ${res.status}`);
        return res.json();
      })
      .then((remote) => {
        if (remote.schemaVersion !== 2 || typeof remote.run?.commit !== 'string' || !remote.checks) {
          throw new Error('Metrics format is missing or outdated. Regenerate this report.');
        }
        for (const key of Object.keys(labels)) {
          if (!states[remote.checks[key]?.state] || typeof remote.checks[key]?.reason !== 'string') {
            throw new Error(`Missing check outcome for ${labels[key]}.`);
          }
          if (remote.checks[key].state === 'passed' && remote[key] == null) {
            throw new Error(`A passed check has no recorded measurement: ${labels[key]}.`);
          }
        }
        setMetrics(remote);
      })
      .catch((cause) => {
        if (cause.name !== 'AbortError') setError(cause.message || 'Unable to read metrics.json.');
      });
    return () => controller.abort();
  }, []);

  if (!metrics) {
    return <main className="app"><h1>Contact Suite · QA Console</h1>
      <p role={error ? 'alert' : 'status'}>{error ? `Report unavailable: ${error}` : 'Loading the recorded QA results…'}</p>
      {error && <p>Serve the downloaded quality artifact over HTTP with its metrics.json file. No sample results are substituted.</p>}
    </main>;
  }

  const { tests, coverage, mutation, dependencyCheck: dep, checks, run } = metrics;
  return (
    <main className="app">
      <header className="header">
        <div>
          <h1>Contact Suite · QA Console</h1>
          <small>{run.workflow} — {run.os} / JDK {run.jdk} · {run.timestamp}</small>
        </div>
        <div className="badge-row">
          <span className="badge">{run.branch}</span>
          <span className="badge" title={run.commit}>#{run.commit.slice(0, 7)}</span>
        </div>
      </header>
      <section className="scope-note">
        <strong>Test scope: {run.testScope}.</strong> {run.testScopeReason}
        <p>Coverage measures executed source lines. Compare jobs only when their source revision, test selection,
          instrumentation, and runtime behavior match. Tests excluded before JUnit runs are not counted as skipped.</p>
      </section>
      <section className="grid">
        <StatCard label="Tests · Surefire + Failsafe" check={checks.tests}
          value={tests ? `${tests.executed} executed` : null}
          detail={tests ? `${tests.passed} passed; ${tests.failed} failures; ${tests.errors} errors; ${tests.skipped} skipped by JUnit. Summed report suite time: ${tests.duration}s (not job wall time).` : null}
        />
        <StatCard label="Line coverage · this test scope" check={checks.coverage}
          value={coverage ? `${coverage.percent}%` : null}
          detail={coverage ? `${coverage.covered} / ${coverage.total} executable lines covered. The Maven gate checks instruction coverage, not this line percentage.` : null}
        />
        <StatCard label="Mutation detection · PIT" check={checks.mutation}
          value={mutation ? `${mutation.percent}%` : null}
          detail={mutation ? `${mutation.detected} detected / ${mutation.total} generated mutants. ${mutation.killed} killed; ${mutation.survived} survived; ${mutation.noCoverage} had no test coverage.` : null}
        >
          {mutation && <p className="detail">Reported outcomes: {Object.entries(mutation.statuses).map(([name, count]) => `${name.toLowerCase()}: ${count}`).join('; ')}.</p>}
        </StatCard>
        <StatCard label="Dependency security · OWASP DC" check={checks.dependencyCheck}
          value={dep ? `${dep.vulnerableDeps} affected records` : null}
          detail={dep ? `${dep.scanned} dependency records scanned; ${dep.uniqueAdvisories} distinct advisory IDs; ${dep.findings} dependency/advisory matches.` : null}
        >
          {dep && <>
            <p className="detail">One dependency can match several advisories; one advisory can affect several dependencies.</p>
            <ul className="severity-list" aria-label="Severity of dependency/advisory matches">
              {Object.entries(dep.vulnerabilities).map(([level, count]) => (
                <li key={level}><span className="severity-dot" style={{ background: severityDotColor[level] || '#94a3b8' }} />{level.toUpperCase()}: {count} matches</li>
              ))}
            </ul>
          </>}
        </StatCard>
      </section>
      <section className="check-list" aria-label="Recorded check outcomes">
        <h2>Recorded check outcomes</h2>
        {Object.entries(checks).map(([key, check]) => (
          <div key={key}><strong>{labels[key]}</strong><CheckStatus check={check} /></div>
        ))}
        <p>Stage durations are not reported because the source reports do not record workflow timing.</p>
      </section>
      <div className="links">
        {coverage && <a className="link-button" href="../jacoco/index.html">JaCoCo report</a>}
        {metrics.spotbugs && <a className="link-button" href="../../spotbugs.html">SpotBugs report</a>}
        {dep && <a className="link-button" href="../../dependency-check-report.html">Dependency-Check report</a>}
        {mutation && <a className="link-button" href="../../pit-reports/index.html">PIT report</a>}
      </div>
    </main>
  );
}

export default App;
