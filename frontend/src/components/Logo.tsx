import iconUrl from "../../../brand/myonlineretail-icon.svg";
import onDark from "../../../brand/myonlineretail-on-dark.svg";
import onLight from "../../../brand/myonlineretail-on-light.svg";
import type { ThemeName } from "../theme";

export { iconUrl };

export function Logo({ theme, height }: { theme: ThemeName; height: number }) {
  return <img className="logo" src={theme === "dark" ? onDark : onLight} alt="MyOnlineRetail" style={{ height }} />;
}
