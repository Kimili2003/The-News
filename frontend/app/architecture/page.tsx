import Link from "next/link";

const PIPELINE = [
  {
    number: "01",
    title: "Collect",
    detail: "Query expansion searches approved source categories in parallel. Every result keeps its URL, publisher, timestamp, and discovery context."
  },
  {
    number: "02",
    title: "Classify",
    detail: "Source policy separates primary evidence, reporting, engineering activity, background context, and community signals before analysis."
  },
  {
    number: "03",
    title: "Extract",
    detail: "The analysis layer turns passages into atomic claims and evidence records. Contradictions and missing evidence remain explicit."
  },
  {
    number: "04",
    title: "Connect",
    detail: "A graph links topics, events, claims, evidence, entities, and sources. Relationships remain traceable to stored records."
  },
  {
    number: "05",
    title: "Answer",
    detail: "RAG retrieves relevant records; GraphRAG follows their relationships. Answers include citations or decline when support is insufficient."
  }
];

const NODE_TYPES = [
  { label: "Topic", tone: "topic" },
  { label: "Event", tone: "event" },
  { label: "Claim", tone: "claim" },
  { label: "Evidence", tone: "evidence" },
  { label: "Source", tone: "source" }
];

export default function ArchitecturePage() {
  return (
    <div className="architecture-page">
      <section className="architecture-hero">
        <div>
          <span className="eyebrow">How it works</span>
          <h1>From an open question to a traceable answer.</h1>
        </div>
        <p>
          THENEWS is not a generic news summarizer. It preserves the path from a source to a claim,
          from a claim to supporting or contradicting evidence, and from that evidence to the final brief.
        </p>
      </section>

      <section className="architecture-section" aria-labelledby="pipeline-title">
        <header className="section-heading">
          <span className="eyebrow">Pipeline</span>
          <h2 id="pipeline-title">Five deliberate steps</h2>
          <p>The system keeps collection, interpretation, and confidence separate so activity is never presented as fact.</p>
        </header>
        <ol className="architecture-pipeline">
          {PIPELINE.map((step) => (
            <li key={step.number}>
              <span>{step.number}</span>
              <h3>{step.title}</h3>
              <p>{step.detail}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="rag-comparison" aria-labelledby="retrieval-title">
        <div className="rag-copy">
          <span className="eyebrow">Retrieval design</span>
          <h2 id="retrieval-title">RAG finds the records. GraphRAG explains the relationships.</h2>
          <p>
            Standard retrieval is excellent for locating the most relevant claims and evidence. Graph traversal adds the
            structure required for questions about agreement, provenance, entities, and unresolved gaps.
          </p>
          <dl className="rag-definitions">
            <div>
              <dt>RAG</dt>
              <dd>Question → relevant claims and evidence → cited response</dd>
            </div>
            <div>
              <dt>GraphRAG</dt>
              <dd>Question → relevant graph nodes → connected evidence paths → cited response</dd>
            </div>
          </dl>
        </div>

        <div className="graph-explainer" aria-label="Example evidence graph">
          <div className="graph-question">“What supports this claim?”</div>
          <div className="graph-node-row">
            {NODE_TYPES.map((node, index) => (
              <div className="graph-node-pair" key={node.label}>
                <div className={`architecture-node node-${node.tone}`}>
                  <span aria-hidden="true" />
                  {node.label}
                </div>
                {index < NODE_TYPES.length - 1 ? <b aria-hidden="true">→</b> : null}
              </div>
            ))}
          </div>
          <p>Each hop carries a typed relationship and a reference to a real stored record.</p>
        </div>
      </section>

      <section className="trust-section" aria-labelledby="trust-title">
        <div className="section-heading">
          <span className="eyebrow">Trust model</span>
          <h2 id="trust-title">Uncertainty is part of the result.</h2>
        </div>
        <div className="trust-grid">
          <article>
            <span className="trust-symbol trust-confirmed">A</span>
            <h3>Confidence</h3>
            <p>Measures how strongly independent evidence supports a claim.</p>
          </article>
          <article>
            <span className="trust-symbol trust-signal">S</span>
            <h3>Signal</h3>
            <p>Measures observable activity or attention without treating it as confirmation.</p>
          </article>
          <article>
            <span className="trust-symbol trust-gap">?</span>
            <h3>Evidence gaps</h3>
            <p>Show exactly what is missing, disputed, or still dependent on corroboration.</p>
          </article>
        </div>
      </section>

      <section className="architecture-cta">
        <div>
          <span className="eyebrow">Try the pipeline</span>
          <h2>Choose a topic and watch every stage happen.</h2>
        </div>
        <Link className="primary-button" href="/workspace">Start an analysis</Link>
      </section>
    </div>
  );
}
