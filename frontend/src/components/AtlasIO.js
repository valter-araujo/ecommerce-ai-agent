import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
// What the last answer read, wrote and decided in Atlas: the core of the demo.
// Phone: the first rows, with a button for the rest. Projector: one line per step, a click shows its detail.
import { useState } from "react";
import { totalMs } from "../atlasIO";
const COLLAPSED_ROWS = 3;
export function AtlasIO({ t, steps, compact }) {
    return (_jsxs("section", { "aria-label": "Atlas I/O", className: compact ? "atlas-io compact" : "atlas-io", children: [_jsxs("h2", { children: ["Atlas I/O ", steps.length > 0 && _jsx("span", { className: "meta", children: t.lastAnswer(steps.length, totalMs(steps)) })] }), steps.length === 0 && _jsx("p", { className: "io-empty", children: t.emptyIO }), compact ? _jsx(PhoneSteps, { t: t, steps: steps }) : _jsx(ProjectorSteps, { steps: steps }), !compact && _jsx("p", { className: "io-footer", children: t.ioFooter })] }));
}
function PhoneSteps({ t, steps }) {
    const [open, setOpen] = useState(false);
    const shown = open ? steps : steps.slice(0, COLLAPSED_ROWS);
    return (_jsxs(_Fragment, { children: [_jsx("ol", { children: shown.map((step, index) => (_jsxs("li", { className: `step op-${step.op.toLowerCase()}`, children: [_jsx("span", { className: "op", children: step.op }), _jsxs("span", { className: "what", children: [_jsx("span", { className: "target", children: step.target }), _jsx("span", { className: "detail", children: step.detail })] })] }, index))) }), steps.length > COLLAPSED_ROWS && (_jsx("button", { type: "button", className: "link-button", "aria-expanded": open, onClick: () => setOpen(!open), children: open ? t.fewerSteps : t.allSteps(steps.length) }))] }));
}
function ProjectorSteps({ steps }) {
    const [openRow, setOpenRow] = useState(null);
    return (_jsx("ol", { className: "io-rows", children: steps.map((step, index) => {
            const open = openRow === index;
            return (_jsxs("li", { className: `op-${step.op.toLowerCase()}`, children: [_jsxs("button", { type: "button", "aria-expanded": open, onClick: () => setOpenRow(open ? null : index), children: [_jsx("span", { className: "op", children: step.op }), _jsxs("span", { className: "target", children: [step.target, " ", _jsxs("span", { className: "node", children: ["\u00B7 ", step.node] })] }), _jsxs("span", { className: "ms", children: [step.ms, " ms ", _jsx("span", { "aria-hidden": "true", children: open ? "▾" : "▸" })] })] }), open && _jsx("p", { className: "detail", children: step.detail })] }, index));
        }) }));
}
