// The same cases as the table, drawn as groups. The table is the accessible version.
import { ReactFlow, type Edge, type Node } from "@xyflow/react"
import "@xyflow/react/dist/style.css"
import type { ReplayData } from "./api"
import { GROUP } from "./words"

const box = { borderRadius: 8, borderColor: "#D5DAE3", color: "#12233E" }

export default function Picture({ data }: { data: Extract<ReplayData, { available: true }> }) {
  const groups = ["mistake", "correct_refusal", "unclear", "none"]
  const nodes: Node[] = [
    { id: "all", position: { x: 390, y: 0 }, data: { label: `${data.searched} refusals searched` }, style: { ...box, width: 220, fontWeight: 600 } },
  ]
  const edges: Edge[] = []
  groups.forEach((group, column) => {
    const rows = data.rows.filter((row) => (row.group ?? "none") === group)
    const x = column * 260
    nodes.push({ id: group, position: { x, y: 90 }, data: { label: `${GROUP[group]}: ${rows.length}` }, style: { ...box, width: 220, fontWeight: 600 } })
    edges.push({ id: `all-${group}`, source: "all", target: group })
    rows.forEach((row, i) => {
      nodes.push({
        id: row.decision_id,
        position: { x: x + (i % 2) * 112, y: 170 + Math.floor(i / 2) * 46 },
        data: { label: row.decision_id },
        style: { ...box, width: 106 },
      })
    })
  })
  return (
    <div className="h-[520px] w-full rounded-lg border bg-card">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        className="light"
        nodesDraggable={false}
        nodesConnectable={false}
        onNodeClick={(_, node) => {
          if (node.id.startsWith("D-")) location.hash = `#/appeals/${node.id}`
        }}
      />
    </div>
  )
}
