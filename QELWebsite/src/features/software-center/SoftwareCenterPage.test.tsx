import { cleanup, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useI18n } from "../../i18n/useI18n";
import { renderAt } from "../../test/render";
import { resources } from "../../i18n/resources";
import { HFSS_STUDENT_URL } from "./HfssSoftwareAccess";
import { SoftwareCenterPage } from "./SoftwareCenterPage";
import { siteContent } from "../../content/siteContent";

const PLATFORM = siteContent().links.platformHttps!;
const card = (id: string) =>
  document.querySelector<HTMLElement>(`[data-resource-id="${id}"]`)!;
function LanguageControl() {
  const { setLocale } = useI18n();
  return (
    <>
      <button onClick={() => setLocale("en")}>Switch English</button>
      <SoftwareCenterPage />
    </>
  );
}
beforeEach(() => {
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
    window.setTimeout(() => callback(performance.now()), 0),
  );
  vi.stubGlobal("cancelAnimationFrame", (id: number) =>
    window.clearTimeout(id),
  );
});
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});
describe("software center interactions", () => {
  it("shows the bilingual VPN portal as a website entrance without fetching it or offering a guessed LAN link", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    renderAt("/workspace/software", <LanguageControl />);
    expect(
      within(
        screen.getByLabelText(resources["zh-TW"].softwarePage.catalogOverview),
      ).getByText("10"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /實驗室內網資源/ }));
    expect(document.querySelectorAll("[data-resource-id]")).toHaveLength(2);
    const portal = within(card("quantum-platform"));
    expect(portal.getByText("Web")).toBeInTheDocument();
    expect(
      portal.getByText("需連接 Tailscale", {
        selector: ".software-vpn-tag span",
      }),
    ).toBeInTheDocument();
    await user.click(portal.getByRole("button", { name: "展開 量子工程平台" }));
    const link = portal.getByRole("link", { name: /開啟量子工程平台/ });
    expect(link).toHaveAttribute("href", PLATFORM);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(
      portal.getByText(resources["zh-TW"].softwarePage.vpnOnlyInstruction),
    ).toBeInTheDocument();
    expect(portal.queryByRole("button", { name: "實驗室網路" })).toBeNull();
    expect(portal.queryByRole("heading", { name: "下載" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Switch English" }));
    expect(
      portal.getByRole("heading", { name: "Quantum Engineering Platform" }),
    ).toBeInTheDocument();
    expect(
      portal.getByText(resources.en.softwarePage.vpnOnlyInstruction),
    ).toBeInTheDocument();
    expect(
      portal.getByRole("link", { name: /Open Quantum Engineering Platform/ }),
    ).toHaveAttribute("href", link.getAttribute("href"));
    expect(fetch).not.toHaveBeenCalled();
  });
  it("browses categories and searches across them without a selected-category restriction", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    expect(document.querySelectorAll("[data-resource-id]")).toHaveLength(4);
    await user.type(screen.getByRole("searchbox"), "LabLogViewer");
    expect(card("log-viewer")).toBeInTheDocument();
    expect(document.querySelectorAll("[data-resource-id]")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: /實驗室內網資源/ }));
    expect(screen.getByRole("searchbox")).toHaveValue("");
    expect(card("paper-library")).toBeInTheDocument();
    await user.type(screen.getByRole("searchbox"), "完全沒有這項工具");
    expect(
      screen.getByRole("heading", { name: "找不到符合的資源" }),
    ).toBeInTheDocument();
  });
  it("opens one PING card with 2.1 first, switches platform-specific versions and closes accessibly", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    const ping = within(card("ping-slicer"));
    await user.click(ping.getByRole("button", { name: "展開 PING Slicer" }));
    let panel = ping.getByRole("tabpanel");
    expect(panel).toHaveAttribute("data-version", "2.1");
    expect(within(panel).getByText(/Windows Only/)).toBeInTheDocument();
    expect(within(panel).queryByText("macOS")).toBeNull();
    await user.click(ping.getByRole("tab", { name: /PING Slicer 3.6/ }));
    panel = ping.getByRole("tabpanel");
    expect(within(panel).getByText("macOS")).toBeInTheDocument();
    expect(within(panel).getAllByRole("link")).toHaveLength(2);
    await user.keyboard("{ArrowLeft}");
    expect(ping.getByRole("tabpanel")).toHaveAttribute("data-version", "2.1");
    await user.click(ping.getByRole("button", { name: "收合 PING Slicer" }));
    expect(ping.queryByRole("tabpanel")).toBeNull();
    expect(
      ping.getByRole("button", { name: "展開 PING Slicer" }),
    ).toHaveAttribute("aria-expanded", "false");
  });
  it("keeps USB-only HFSS downloads absent and automation scripts as separate Lab App instructions", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    const hfss = within(card("hfss"));
    expect(hfss.getByText("Windows")).toBeInTheDocument();
    expect(hfss.queryByText("macOS")).toBeNull();
    expect(hfss.queryByText("平台待確認")).toBeNull();
    await user.click(hfss.getByRole("button", { name: "展開 Ansys HFSS" }));
    const access = within(hfss.getByTestId("hfss-software-access"));
    expect(
      access.getByText(resources["zh-TW"].hfssAccess.labDescription),
    ).toBeInTheDocument();
    expect(
      access.getByText(resources["zh-TW"].hfssAccess.disclaimer),
    ).toBeInTheDocument();
    expect(access.getByRole("link")).toHaveAttribute("href", HFSS_STUDENT_URL);
    expect(access.getByRole("link")).toHaveAttribute("target", "_blank");
    expect(hfss.queryByRole("heading", { name: "下載" })).toBeNull();
    expect(hfss.getAllByRole("link")).toHaveLength(3);
    expect(
      hfss.getByRole("link", { name: /HFSS 官方產品資訊/ }),
    ).toHaveAttribute(
      "href",
      "https://www.ansys.com/products/electronics/ansys-hfss",
    );
    expect(card("hfss")).toHaveClass("software-card--hfss-expanded");
    expect(
      hfss.getByRole("heading", { name: "HFSS 自動化腳本" }),
    ).toBeInTheDocument();
    expect(
      hfss.getByText("請在nas下載Lab App後開啟下載，詳細問題請問實驗室學長姐"),
    ).toBeInTheDocument();
    expect(hfss.queryByRole("heading", { name: "教學影片" })).toBeNull();
  });
  it("shows the complete English HFSS access only inside its expanded card and hides it from keyboard on collapse", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <LanguageControl />);
    await user.click(screen.getByRole("button", { name: "Switch English" }));
    const hfss = within(card("hfss"));
    expect(hfss.queryByRole("link", { name: /Student/ })).toBeNull();
    await user.click(hfss.getByRole("button", { name: "Expand Ansys HFSS" }));
    expect(
      hfss.getByText(resources.en.hfssAccess.disclaimer),
    ).toBeInTheDocument();
    expect(
      hfss.getByText(resources.en.hfssAccess.licenseNote),
    ).toBeInTheDocument();
    expect(
      hfss.getByText(resources.en.hfssAccess.studentDescription),
    ).toBeInTheDocument();
    expect(hfss.queryByRole("heading", { name: "Download" })).toBeNull();
    expect(
      document.querySelectorAll("[data-testid='hfss-software-access']"),
    ).toHaveLength(1);
    await user.click(hfss.getByRole("button", { name: "Collapse Ansys HFSS" }));
    expect(hfss.queryByRole("link", { name: /Student/ })).toBeNull();
    expect(card("hfss")).not.toHaveClass("software-card--hfss-expanded");
    expect(card("hfss").querySelector("[inert]")).toBeInTheDocument();
  });
  it("switches paired download/platform/phone links together, with the phone viewer in Notes and no automatic fetch", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    await user.click(screen.getByRole("button", { name: /實驗室開發軟體/ }));
    const measurement = within(card("measurement"));
    await user.click(measurement.getByRole("button", { name: /展開/ }));
    expect(
      measurement.getByRole("button", { name: "外部網路 · VPN" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(measurement.getByRole("link", { name: /內網下載/ })).toHaveAttribute(
      "href",
      "http://100.114.33.20:8765/get",
    );
    const note = measurement
      .getByRole("heading", { name: "備註" })
      .closest("section")!;
    expect(
      within(note).getByRole("link", { name: /手機即時量測/ }),
    ).toHaveAttribute("href", "http://100.114.33.20:8765/m");
    await user.click(measurement.getByRole("button", { name: "實驗室網路" }));
    expect(measurement.getByRole("link", { name: /內網下載/ })).toHaveAttribute(
      "href",
      "http://192.168.50.2:8765/get",
    );
    expect(
      measurement.getByRole("link", { name: /Lab App 平台/ }),
    ).toHaveAttribute("href", "http://192.168.50.2:8765/");
    expect(
      within(note).getByRole("link", { name: /手機即時量測/ }),
    ).toHaveAttribute("href", "http://192.168.50.2:8765/m");
    expect(
      measurement.getByText(resources["zh-TW"].softwarePage.labNetworkHint),
    ).toBeInTheDocument();
    expect(
      measurement.getByRole("link", { name: /PDF 操作教學/ }),
    ).toHaveAttribute("href", "/software-guides/measurement-guide.pdf");
    for (const link of measurement.getAllByRole("link")) {
      expect(link).toHaveAttribute("target", "_blank");
      expect(link).toHaveAttribute("rel", "noopener noreferrer");
    }
    await user.keyboard("{Home}");
    expect(
      measurement.getByRole("button", { name: "外部網路 · VPN" }),
    ).toHaveFocus();
    expect(measurement.getByRole("link", { name: /內網下載/ })).toHaveAttribute(
      "href",
      "http://100.114.33.20:8765/get",
    );
    expect(document.querySelector("iframe")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
    expect(document.querySelector('[href*="get/setup"]')).toBeNull();
  });
  it("provides paired paper-library and separate HFSS script-platform entrances without an installer", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    const hfss = within(card("hfss"));
    await user.click(hfss.getByRole("button", { name: /展開/ }));
    await user.click(hfss.getByRole("button", { name: "實驗室網路" }));
    expect(hfss.getByRole("link", { name: /Lab App 平台/ })).toHaveAttribute(
      "href",
      "http://192.168.50.2:8765/",
    );
    expect(hfss.queryByRole("heading", { name: "下載" })).toBeNull();
    expect(
      hfss.getByRole("link", { name: /前往 Ansys 官方學生版/ }),
    ).toHaveAttribute("href", HFSS_STUDENT_URL);
    await user.click(screen.getByRole("button", { name: /實驗室內網資源/ }));
    const paper = within(card("paper-library"));
    await user.click(paper.getByRole("button", { name: /展開/ }));
    await user.click(paper.getByRole("button", { name: "實驗室網路" }));
    expect(paper.getByRole("link", { name: /論文庫內網入口/ })).toHaveAttribute(
      "href",
      "http://192.168.50.2:8080/",
    );
    expect(paper.queryByRole("heading", { name: "備註" })).toBeNull();
  });
  it("uses the same bilingual network selector and preserves the read-software pairing", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <LanguageControl />);
    await user.click(screen.getByRole("button", { name: "Switch English" }));
    await user.click(
      screen.getByRole("button", { name: /Lab-developed Software/ }),
    );
    const log = within(card("log-viewer"));
    await user.click(log.getByRole("button", { name: "Expand LabLogViewer" }));
    const vpn = log.getByRole("button", { name: "Outside the lab · VPN" });
    vpn.focus();
    await user.keyboard("{ArrowRight}");
    expect(
      log.getByRole("button", { name: "Laboratory network" }),
    ).toHaveFocus();
    expect(
      log.getByRole("link", { name: /Intranet download/ }),
    ).toHaveAttribute("href", "http://192.168.50.2:8765/get");
    expect(
      log.getByText(resources.en.softwarePage.labNetworkHint),
    ).toBeInTheDocument();
    expect(log.queryByRole("heading", { name: "Notes" })).toBeNull();
  });
  it("navigates from the VPN resource to the Tailscale card with focus and the distinct lab PDF slot", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    await user.click(screen.getByRole("button", { name: /實驗室內網資源/ }));
    await user.click(
      within(card("paper-library")).getByRole("button", {
        name: "展開 實驗室論文庫",
      }),
    );
    await user.click(
      screen.getByRole("button", { name: /查看 Tailscale 與連線教學/ }),
    );
    await waitFor(() =>
      expect(
        within(card("tailscale")).getByRole("button", {
          name: "收合 Tailscale VPN",
        }),
      ).toHaveFocus(),
    );
    expect(
      within(card("tailscale")).getByText("實驗室 VPN 連線 PDF 教學"),
    ).toBeInTheDocument();
    expect(
      within(card("tailscale")).queryByRole("link", { name: /PDF/ }),
    ).toHaveAttribute("href", "/software-guides/lab-vpn-guide.pdf");
  });
  it("shows real supplied entries and guides with VPN reminders and confirmed platforms", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    const autocad = within(card("autocad"));
    await user.click(autocad.getByRole("button", { name: /展開/ }));
    expect(
      autocad.getByRole("link", { name: /教育版申請與下載/ }),
    ).toHaveAttribute(
      "href",
      "https://www.autodesk.com/education/edu-software/overview",
    );
    expect(autocad.queryByRole("heading", { name: "教學影片" })).toBeNull();
    await user.click(screen.getByRole("button", { name: /實驗室內網資源/ }));
    const paper = within(card("paper-library"));
    await user.click(paper.getByRole("button", { name: /展開/ }));
    expect(paper.getByRole("link", { name: /論文庫內網入口/ })).toHaveAttribute(
      "href",
      "http://100.114.33.20:8080/",
    );
    expect(paper.queryByRole("link", { name: /下載/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: /實驗室開發軟體/ }));
    for (const id of [
      "measurement",
      "log-viewer",
      "time-domain",
      "document-processor",
    ]) {
      const scope = within(card(id));
      expect(scope.getByText("macOS")).toBeInTheDocument();
      expect(scope.getByText("Windows")).toBeInTheDocument();
      if (["measurement", "log-viewer"].includes(id)) {
        await user.click(scope.getByRole("button", { name: /展開/ }));
        expect(scope.getByRole("link", { name: /內網下載/ })).toHaveAttribute(
          "href",
          "http://100.114.33.20:8765/get",
        );
        expect(scope.getByRole("link", { name: /PDF/ })).toHaveAttribute(
          "href",
          `/software-guides/${id === "measurement" ? "measurement" : "log-viewer"}-guide.pdf`,
        );
      }
    }
  });
  it("shows development items as noninteractive future slots without invented release data", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <SoftwareCenterPage />);
    await user.click(screen.getByRole("button", { name: /實驗室開發軟體/ }));
    for (const id of ["time-domain", "document-processor"]) {
      const scope = within(card(id));
      await user.click(scope.getByRole("button", { name: /展開/ }));
      expect(scope.queryByRole("link")).toBeNull();
      expect(scope.getByText("未來下載")).toBeInTheDocument();
      expect(scope.getByText("發布版本待補充")).toBeInTheDocument();
    }
  });
  it("uses the existing locale provider for the title, categories, statuses and pending labels", async () => {
    const user = userEvent.setup();
    renderAt("/workspace/software", <LanguageControl />);
    await user.click(screen.getByRole("button", { name: "Switch English" }));
    expect(
      screen.getByRole("heading", { level: 1, name: "Software & Code" }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: /Lab-developed Software/ }),
    );
    await user.click(
      within(card("time-domain")).getByRole("button", {
        name: "Expand Time Domain",
      }),
    );
    expect(
      within(card("time-domain")).getByText("In Development"),
    ).toBeInTheDocument();
    expect(
      within(card("time-domain")).getAllByText("Coming Soon"),
    ).toHaveLength(3);
  });
});
