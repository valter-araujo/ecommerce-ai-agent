import { jsx as _jsx } from "react/jsx-runtime";
import iconUrl from "../../../brand/myonlineretail-icon.svg";
import onDark from "../../../brand/myonlineretail-on-dark.svg";
import onLight from "../../../brand/myonlineretail-on-light.svg";
export { iconUrl };
export function Logo({ theme, height }) {
    return _jsx("img", { className: "logo", src: theme === "dark" ? onDark : onLight, alt: "MyOnlineRetail", style: { height } });
}
