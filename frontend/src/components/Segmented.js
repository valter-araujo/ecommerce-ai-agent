import { jsx as _jsx } from "react/jsx-runtime";
export function Segmented(props) {
    return (_jsx("div", { className: "segmented", children: props.options.map((option) => (_jsx("button", { type: "button", "aria-pressed": option.value === props.value, onClick: () => props.onChange(option.value), children: option.label }, option.value))) }));
}
