"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { TopicGraphEdge, TopicGraphNode, TopicGraphView } from "@/types/intelligence";

/**
 * Interactive force-directed evidence graph.
 *
 * Pure SVG + a tiny custom force simulation — no D3 dependency. Supports:
 *   * dragging individual nodes (they stick where you let go)
 *   * panning the canvas (drag empty space)
 *   * zoom in/out (wheel)
 *   * clicking a node to surface details upstream
 */

const NODE_COLOR: Record<string, string> = {
  topic: "#2563eb",
  event: "#9333ea",
  claim: "#16a34a",
  evidence: "#0d9488",
  source: "#6b7280",
  entity: "#d97706",
  evidence_gap: "#ea580c",
  community_signal: "#dc2626"
};

const EDGE_STYLE: Record<string, { color: string; dash?: string; width?: number }> = {
  claim_supported_by_evidence: { color: "#16a34a", width: 1.6 },
  claim_contradicted_by_evidence: { color: "#dc2626", dash: "6 4", width: 1.6 },
  claim_mentioned_by_evidence: { color: "#94a3b8", dash: "3 3" },
  evidence_from_source: { color: "#6b7280" },
  topic_has_event: { color: "#2563eb", width: 1.4 },
  topic_has_claim: { color: "#2563eb", width: 1.4 },
  event_has_claim: { color: "#9333ea", width: 1.4 },
  event_involves_entity: { color: "#d97706" },
  claim_mentions_entity: { color: "#d97706", dash: "4 4" },
  claim_has_evidence_gap: { color: "#ea580c", dash: "5 5" }
};

type SimNode = {
  id: string;
  type: string;
  label: string;
  ref_id?: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  fx: number | null;
  fy: number | null;
  r: number;
};

type SimEdge = {
  id: string;
  source: string;
  target: string;
  type: string;
};

const NODE_RADIUS: Record<string, number> = {
  topic: 24,
  event: 16,
  claim: 12,
  evidence: 9,
  source: 13,
  entity: 11,
  evidence_gap: 10,
  community_signal: 11
};

function radiusFor(type: string) {
  return NODE_RADIUS[type] ?? 10;
}

export function ForceGraph({
  graph,
  height = 560,
  onNodeClick
}: {
  graph: TopicGraphView;
  height?: number;
  onNodeClick?: (n: TopicGraphNode) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(900);
  useEffect(() => {
    function measure() {
      if (containerRef.current) setWidth(containerRef.current.clientWidth);
    }
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);

  // Build the simulation state once per graph identity.
  // Hard cap to keep the force simulation interactive — the full graph is
  // always available via the /graph endpoint; here we sample the most
  // meaningful nodes (topic + events + claims + evidence + sources + a
  // handful of entities/gaps) for visualization.
  const MAX_NODES = 250;
  const initial = useMemo(() => {
    const priority: Record<string, number> = {
      topic: 0,
      event: 1,
      claim: 2,
      evidence: 3,
      source: 4,
      entity: 5,
      evidence_gap: 6,
      community_signal: 7
    };
    const sortedNodes = [...graph.nodes].sort(
      (a, b) => (priority[a.type] ?? 99) - (priority[b.type] ?? 99)
    );
    const picked = sortedNodes.slice(0, MAX_NODES);
    const pickedIds = new Set(picked.map((n) => n.id));
    const nodes: SimNode[] = picked.map((n, i) => {
      const angle = (i / Math.max(1, picked.length)) * Math.PI * 2;
      const r0 = 80 + (i % 3) * 60;
      return {
        id: n.id,
        type: n.type,
        label: n.label,
        ref_id: n.ref_id,
        x: width / 2 + Math.cos(angle) * r0,
        y: height / 2 + Math.sin(angle) * r0,
        vx: 0,
        vy: 0,
        fx: null,
        fy: null,
        r: radiusFor(n.type)
      };
    });
    const edges: SimEdge[] = graph.edges
      .filter((e) => pickedIds.has(e.source) && pickedIds.has(e.target))
      .map((e) => ({ id: e.id, source: e.source, target: e.target, type: e.type }));
    return { nodes, edges, hidden: graph.nodes.length - picked.length };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graph]);

  const [nodes, setNodes] = useState<SimNode[]>(initial.nodes);
  const edges = initial.edges;
  const nodesRef = useRef<SimNode[]>(nodes);
  nodesRef.current = nodes;

  // Pan / zoom state.
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });

  const draggingNode = useRef<string | null>(null);
  const dragOffset = useRef({ x: 0, y: 0 });
  const panning = useRef(false);
  const panStart = useRef({ x: 0, y: 0, panX: 0, panY: 0 });

  // Reset when graph identity changes.
  useEffect(() => {
    setNodes(initial.nodes);
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, [initial.nodes]);

  // Force simulation loop. Runs while mounted; iterations naturally cool down.
  useEffect(() => {
    let raf = 0;
    let iterations = 0;
    const MAX_ITERS = 400;

    const tick = () => {
      iterations++;
      const arr = nodesRef.current;
      const n = arr.length;
      if (n === 0) {
        return;
      }
      const alpha = Math.max(0.02, 0.6 * Math.exp(-iterations / 120));
      const k = 70; // ideal edge length
      const repel = 1800; // repulsion strength
      const center = { x: width / 2, y: height / 2 };

      // Build id index
      const idx: Record<string, SimNode> = {};
      for (const node of arr) idx[node.id] = node;

      // Repulsive force between all pairs
      for (let i = 0; i < n; i++) {
        const a = arr[i];
        if (a.fx != null) continue;
        for (let j = i + 1; j < n; j++) {
          const b = arr[j];
          let dx = a.x - b.x;
          let dy = a.y - b.y;
          let distSq = dx * dx + dy * dy;
          if (distSq < 1) {
            dx = Math.random() - 0.5;
            dy = Math.random() - 0.5;
            distSq = dx * dx + dy * dy + 1;
          }
          const dist = Math.sqrt(distSq);
          const f = repel / distSq;
          const fx = (dx / dist) * f;
          const fy = (dy / dist) * f;
          a.vx += fx * alpha;
          a.vy += fy * alpha;
          if (b.fx == null) {
            b.vx -= fx * alpha;
            b.vy -= fy * alpha;
          }
        }
      }

      // Spring force on edges
      for (const e of edges) {
        const a = idx[e.source];
        const b = idx[e.target];
        if (!a || !b) continue;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const force = (dist - k) * 0.06;
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        if (a.fx == null) {
          a.vx += fx * alpha;
          a.vy += fy * alpha;
        }
        if (b.fx == null) {
          b.vx -= fx * alpha;
          b.vy -= fy * alpha;
        }
      }

      // Mild pull toward the center to keep things on screen
      for (const node of arr) {
        if (node.fx != null) {
          node.x = node.fx;
          node.y = node.fy ?? node.y;
          node.vx = 0;
          node.vy = 0;
          continue;
        }
        const dx = center.x - node.x;
        const dy = center.y - node.y;
        node.vx += dx * 0.0015 * alpha;
        node.vy += dy * 0.0015 * alpha;

        // Damping
        node.vx *= 0.86;
        node.vy *= 0.86;
        // Integrate
        node.x += node.vx;
        node.y += node.vy;
      }

      setNodes([...arr]);

      if (iterations < MAX_ITERS) {
        raf = requestAnimationFrame(tick);
      }
    };

    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [edges, width, height]);

  // Wheel zoom
  function onWheel(e: React.WheelEvent<SVGSVGElement>) {
    e.preventDefault();
    const next = Math.min(3, Math.max(0.35, zoom * (e.deltaY < 0 ? 1.1 : 0.9)));
    setZoom(next);
  }

  // Coordinate mapping screen → graph
  function toGraphCoords(screenX: number, screenY: number) {
    const svg = (containerRef.current?.querySelector("svg") as SVGSVGElement) || null;
    const rect = svg?.getBoundingClientRect();
    const sx = rect ? screenX - rect.left : screenX;
    const sy = rect ? screenY - rect.top : screenY;
    return {
      x: (sx - pan.x) / zoom,
      y: (sy - pan.y) / zoom
    };
  }

  function onMouseDown(e: React.MouseEvent<SVGElement>, id: string | null) {
    if (id) {
      const node = nodesRef.current.find((n) => n.id === id);
      if (!node) return;
      const { x, y } = toGraphCoords(e.clientX, e.clientY);
      dragOffset.current = { x: x - node.x, y: y - node.y };
      node.fx = node.x;
      node.fy = node.y;
      draggingNode.current = id;
    } else {
      panning.current = true;
      panStart.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
    }
  }

  function onMouseMove(e: React.MouseEvent<SVGElement>) {
    if (draggingNode.current) {
      const id = draggingNode.current;
      const node = nodesRef.current.find((n) => n.id === id);
      if (!node) return;
      const { x, y } = toGraphCoords(e.clientX, e.clientY);
      node.fx = x - dragOffset.current.x;
      node.fy = y - dragOffset.current.y;
      node.x = node.fx;
      node.y = node.fy;
      setNodes([...nodesRef.current]);
    } else if (panning.current) {
      setPan({
        x: panStart.current.panX + (e.clientX - panStart.current.x),
        y: panStart.current.panY + (e.clientY - panStart.current.y)
      });
    }
  }

  function onMouseUp() {
    draggingNode.current = null;
    panning.current = false;
    // Leave fx/fy set so the node stays where the user left it.
  }

  function onResetView() {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    // Unpin all nodes so the simulation re-distributes them.
    for (const node of nodesRef.current) {
      node.fx = null;
      node.fy = null;
    }
    setNodes([...nodesRef.current]);
  }

  return (
    <div ref={containerRef} className="force-graph">
      <div className="force-toolbar">
        <button onClick={() => setZoom((z) => Math.min(3, z * 1.2))} aria-label="Zoom in">+</button>
        <button onClick={() => setZoom((z) => Math.max(0.35, z * 0.83))} aria-label="Zoom out">−</button>
        <button onClick={onResetView}>Reset</button>
        <span className="small muted">
          Drag a node · scroll to zoom · drag empty space to pan
          {initial.hidden > 0 ? <>  · <strong>{nodes.length} of {nodes.length + initial.hidden} nodes shown</strong></> : null}
        </span>
      </div>
      <svg
        width="100%"
        height={height}
        onMouseDown={(e) => onMouseDown(e, null)}
        onMouseMove={onMouseMove}
        onMouseUp={onMouseUp}
        onMouseLeave={onMouseUp}
        onWheel={onWheel}
        role="img"
        aria-label="Interactive evidence graph"
      >
        <defs>
          <marker id="fg-arrowhead" markerHeight="6" markerWidth="6" orient="auto" refX="6" refY="3">
            <path d="M0,0 L0,6 L6,3 z" fill="#94a3b8" />
          </marker>
        </defs>
        <g transform={`translate(${pan.x},${pan.y}) scale(${zoom})`}>
          {edges.map((e) => {
            const a = nodes.find((n) => n.id === e.source);
            const b = nodes.find((n) => n.id === e.target);
            if (!a || !b) return null;
            const style = EDGE_STYLE[e.type] ?? { color: "#cbd5e1" };
            return (
              <line
                key={e.id}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke={style.color}
                strokeWidth={style.width ?? 1.1}
                strokeDasharray={style.dash}
                opacity={0.85}
                markerEnd="url(#fg-arrowhead)"
              />
            );
          })}
          {nodes.map((n) => (
            <g
              key={n.id}
              transform={`translate(${n.x},${n.y})`}
              onMouseDown={(ev) => {
                ev.stopPropagation();
                onMouseDown(ev as any, n.id);
              }}
              onClick={(ev) => {
                ev.stopPropagation();
                if (!draggingNode.current && onNodeClick) {
                  const orig = graph.nodes.find((g) => g.id === n.id);
                  if (orig) onNodeClick(orig);
                }
              }}
              style={{ cursor: "grab" }}
            >
              <circle r={n.r} fill={NODE_COLOR[n.type] ?? "#94a3b8"} opacity={0.92} stroke="white" strokeWidth={1.5} />
              {n.type === "evidence_gap" ? (
                <text textAnchor="middle" dy="0.35em" fontSize="10" fill="white" fontWeight="700">!</text>
              ) : null}
              <text textAnchor="middle" dy={n.r + 12} fontSize="10" fill="#334155" pointerEvents="none">
                {n.label.length > 24 ? `${n.label.slice(0, 22)}…` : n.label}
              </text>
            </g>
          ))}
        </g>
      </svg>
      <div className="legend-row small">
        {Object.entries(NODE_COLOR).map(([type, color]) => (
          <span key={type} className="legend-item">
            <span className="legend-dot" style={{ backgroundColor: color }} />
            {type.replaceAll("_", " ")}
          </span>
        ))}
      </div>
    </div>
  );
}
