// React Flow, loaded only when the graph opens.
import "@xyflow/react/dist/base.css";
import { Handle, Position, ReactFlow, ReactFlowProvider, useReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { memo, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Literal, Severity } from "../components/marks";
import { reducedMotion } from "../motion";
import { seconds } from "../styles/tokens";
import { kindWord, placeItems, type Item, type Link, type Place } from "./nodes";

const COLUMN = 260;
const ROW = 64;
type ItemNode = Node<{ item: Item }, "item">;

const Box = memo(function Box({ data, selected }: NodeProps<ItemNode>) {
  return (
    <div className={`node${data.item.kind === "intent" ? " node-action" : ""}${selected ? " node-selected" : ""}`}>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      {data.item.state === "pending_approval" && <span className="waiting-mark" />}
      <span className="node-words">
        <span className="node-name"><Literal value={data.item.label} /></span>
        <span className="note">{kindWord(data.item.kind)}{data.item.severity ? <> <Severity value={data.item.severity} /></> : data.item.state && `, ${data.item.state}`}</span>
      </span>
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </div>
  );
});
const nodeTypes = { item: Box };
const fitOptions = { maxZoom: 1, minZoom: 0.6 };
const proOptions = { hideAttribution: true };
const sameItem = (a: Item, b: Item) => a.label === b.label && a.kind === b.kind && a.state === b.state && a.severity === b.severity;

function Canvas({ items, links }: { items: Item[]; links: Link[] }) {
  const flow = useReactFlow();
  const placed = useRef(new Map<string, Place>());
  const drawn = useRef(new Map<string, ItemNode>());
  const lines = useRef(new Map<string, Edge>());
  const [selected, setSelected] = useState<string>();
  const nodes = useMemo(() => {
    placeItems(placed.current, items, links);
    // What did not change stays the same object, so a late arrival does not draw all the others again.
    return items.map((item): ItemNode => {
      const before = drawn.current.get(item.id);
      if (before && before.selected === (item.id === selected) && sameItem(before.data.item, item)) return before;
      const { column, row } = placed.current.get(item.id)!;
      const node: ItemNode = { id: item.id, type: "item", position: { x: column * COLUMN, y: row * ROW }, data: { item }, selected: item.id === selected, draggable: false, connectable: false, focusable: false };
      drawn.current.set(item.id, node);
      return node;
    });
  }, [items, links, selected]);
  const edges = useMemo(() => links.map((l, i): Edge => {
    const id = `${l.from} ${l.to} ${i}`;
    const edge = lines.current.get(id) ?? { id, source: l.from, target: l.to, focusable: false, selectable: false };
    lines.current.set(id, edge);
    return edge;
  }), [links]);

  const item = items.find((i) => i.id === selected);
  const parents = links.filter((l) => l.to === selected);
  const children = links.filter((l) => l.from === selected);
  const name = (id: string) => items.find((i) => i.id === id)?.label;
  const duration = () => (reducedMotion() ? 0 : seconds["moderate-02"] * 1000);

  const select = (id: string | undefined) => {
    if (!id) return;
    setSelected(id);
    const at = placed.current.get(id)!;
    void flow.setCenter(at.column * COLUMN + 100, at.row * ROW + 20, { zoom: flow.getZoom(), duration: duration() });
  };
  const onKey = (e: KeyboardEvent) => {
    const at = selected ? placed.current.get(selected) : undefined;
    const beside = (step: number) => [...placed.current].find(([, p]) => p.column === at?.column && p.row === at.row + step)?.[0];
    const keys: Record<string, () => void> = {
      ArrowLeft: () => select(parents[0]?.from), ArrowRight: () => select(children[0]?.to),
      ArrowUp: () => select(beside(-1)), ArrowDown: () => select(beside(1)), Home: () => select(items[0]?.id),
      "+": () => void flow.zoomIn(), "-": () => void flow.zoomOut(), "0": () => void flow.fitView(),
    };
    const act = keys[e.key];
    if (!act || e.ctrlKey || e.metaKey || e.altKey) return;
    e.preventDefault();
    if (!selected && e.key.startsWith("Arrow")) select(items[0]?.id);
    else act();
  };
  useEffect(() => {
    if (selected && !items.some((i) => i.id === selected)) setSelected(undefined);
  }, [items, selected]);

  return (
    <div className="graph">
      <div className="graph-tools">
        <button type="button" onClick={() => void flow.zoomOut()} aria-label="Zoom out">−</button>
        <button type="button" onClick={() => void flow.zoomIn()} aria-label="Zoom in">+</button>
        <button type="button" onClick={() => void flow.fitView({ duration: duration() })}>Fit</button>
        <p className="note" role="status">
          {item ? <><Literal value={item.label} />{`, ${[kindWord(item.kind), item.severity, item.state].filter(Boolean).join(", ")}`}. {parents.length ? `Comes from ${parents.map((l) => name(l.from)).join(", ")}. ` : ""}{children.length} after it.</>
            : "Choose an item, or use the arrow keys."}
        </p>
      </div>
      <div className="graph-canvas" tabIndex={0} role="application" aria-label="Graph of items and actions. Arrow keys move between items. The outline shows the same as a list." onKeyDown={onKey}>
        <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={fitOptions} minZoom={0.2} maxZoom={2}
          onlyRenderVisibleElements nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false} disableKeyboardA11y
          deleteKeyCode={null} selectionKeyCode={null} multiSelectionKeyCode={null} zoomOnDoubleClick={false} preventScrolling
          onNodeClick={(_, n) => setSelected(n.id)} onPaneClick={() => setSelected(undefined)} proOptions={proOptions} />
      </div>
    </div>
  );
}

/** The page around it changes with every poll. The graph only when its items do. */
export default memo(function GraphView(props: { items: Item[]; links: Link[] }) {
  return <ReactFlowProvider><Canvas {...props} /></ReactFlowProvider>;
});
