import { describe, expect, it } from "vitest";
import { softwareResources } from "./catalog";
import { findSoftwareResources, publicResourceUrl } from "./resources";
import type { ResourceLink } from "./types";
import { siteContent } from "../../content/siteContent";

const PLATFORM = siteContent().links.platformHttps!;

describe("software resource catalog requirements", () => {
  it("uses original local manufacturer logos for all four official resources", () => {
    const official = softwareResources.filter((r) => r.category === "official");
    expect(official).toHaveLength(4);
    for (const r of official) {
      expect(r.logo?.src).toMatch(/^\/software-logos\//);
      expect(r.logo?.sourceUrl).toMatch(/^https:\/\//);
      expect(r.logo?.alt).toBeTruthy();
    }
  });
  it("uses the supplied Autodesk education entry and omits its video field", () => {
    const r = softwareResources.find((r) => r.id === "autocad")!;
    expect(publicResourceUrl(r.downloadLinks[0]!, r.status)).toBe(
      "https://www.autodesk.com/education/edu-software/overview",
    );
    expect(r.videoLinks).toEqual([]);
    expect(publicResourceUrl(r.websiteLinks[0]!, r.status)).not.toBeNull();
  });
  it("has ten resources including the supplied laboratory portal", () => {
    expect(new Set(softwareResources.map((r) => r.id)).size).toBe(10);
    expect(
      ["official", "lab", "developed"].map(
        (c) => softwareResources.filter((r) => r.category === c).length,
      ),
    ).toEqual([4, 2, 4]);
  });
  it("searches all categories, both languages, descriptions, tags and version labels", () => {
    expect(
      findSoftwareResources(softwareResources, "LabLogViewer", "official").map(
        (r) => r.id,
      ),
    ).toEqual(["log-viewer"]);
    expect(
      findSoftwareResources(softwareResources, "數據讀取", "official").map(
        (r) => r.id,
      ),
    ).toEqual(["log-viewer"]);
    expect(
      findSoftwareResources(softwareResources, "3.6", "lab").map((r) => r.id),
    ).toEqual(["ping-slicer"]);
    expect(
      findSoftwareResources(softwareResources, "LaTeX", "official").map(
        (r) => r.id,
      ),
    ).toEqual(["document-processor"]);
    expect(
      findSoftwareResources(softwareResources, "不存在的軟體", "official"),
    ).toEqual([]);
    expect(
      findSoftwareResources(softwareResources, "  ", "lab").map((r) => r.id),
    ).toEqual(["paper-library", "quantum-platform"]);
  });
  it("enables only the exact supplied VPN portal without inventing a LAN address or installers", () => {
    const resource = softwareResources.find(
      (r) => r.id === "quantum-platform",
    )!;
    const entry = resource.websiteLinks[0]!;
    const url = PLATFORM;
    expect(resource.category).toBe("lab");
    expect(resource.requiresVpn).toBe(true);
    expect(resource.platforms).toEqual(["Web"]);
    expect(resource.versions).toEqual([]);
    expect(resource.downloadLinks).toEqual([]);
    expect(entry.verification).toBe("provided");
    expect(entry.networkUrls).toBeUndefined();
    expect(publicResourceUrl(entry, resource.status)).toBe(url);
    for (const candidate of [
      url + "?token=secret",
      url.replace(":8443", ":443"),
      url.replace("/portal", "/admin"),
      url.replace("https://", "http://"),
      url.replace("https://", "https://user:secret@"),
    ]) {
      expect(publicResourceUrl({ ...entry, url: candidate }, "lab")).toBeNull();
    }
    expect(
      publicResourceUrl({ ...entry, verification: "pending" }, "lab"),
    ).toBeNull();
    expect(publicResourceUrl(entry, "development")).toBeNull();
    expect(
      findSoftwareResources(softwareResources, "量子工程平台", "official").map(
        (r) => r.id,
      ),
    ).toEqual(["quantum-platform"]);
    expect(
      findSoftwareResources(
        softwareResources,
        "Quantum Engineering Platform",
        "official",
      ).map((r) => r.id),
    ).toEqual(["quantum-platform"]);
  });
  it("keeps PING platform support per version, with 2.1 recommended first", () => {
    const r = softwareResources.find((r) => r.id === "ping-slicer")!;
    expect(r.versions.map((v) => [v.id, v.platforms, v.status])).toEqual([
      ["2.1", ["Windows"], "recommended"],
      ["3.6", ["Windows", "macOS"], "alternative"],
    ]);
    expect(r.versions[1]!.downloadLinks).toHaveLength(2);
  });
  it("never distributes HFSS itself, while providing separate Lab App script instructions", () => {
    const r = softwareResources.find((r) => r.id === "hfss")!;
    expect(r.status).toBe("usb-only");
    expect(r.downloadLinks).toEqual([]);
    expect(r.videoLinks).toEqual([]);
    expect(r.platforms).toEqual(["Windows"]);
    expect(r.additionalTools[0]?.titleEn).toBe("HFSS Automation Scripts");
    expect(r.additionalTools[0]?.downloadLinks).toEqual([]);
    expect(r.additionalTools[0]?.description).toBe(
      "請在nas下載Lab App後開啟下載，詳細問題請問實驗室學長姐",
    );
  });
  it("keeps missing slots empty and lab versions unknown, with user-confirmed platforms", () => {
    for (const r of softwareResources) {
      const links = [
        ...r.downloadLinks,
        ...r.websiteLinks,
        ...r.pdfGuides,
        ...r.videoLinks,
        ...r.additionalTools.flatMap((a) => a.downloadLinks),
        ...r.versions.flatMap((v) => v.downloadLinks),
      ];
      for (const link of links) {
        if (link.verification === "pending") expect(link.url).toBeNull();
      }
      if (
        [
          "measurement",
          "log-viewer",
          "time-domain",
          "document-processor",
        ].includes(r.id)
      ) {
        expect(r.platforms).toEqual(["macOS", "Windows"]);
        expect(r.versions).toEqual([]);
      }
    }
  });
  it("separates Tailscale official guides from the supplied laboratory PDF", () => {
    const r = softwareResources.find((r) => r.id === "tailscale")!;
    expect(r.platforms).toEqual([
      "Windows",
      "macOS",
      "Linux",
      "iOS",
      "Android",
    ]);
    expect(r.videoLinks[0]?.audience).toBe("public");
    expect(r.pdfGuides[0]?.audience).toBe("public");
    expect(publicResourceUrl(r.pdfGuides[0]!, r.status)).toBe(
      "/software-guides/lab-vpn-guide.pdf",
    );
  });
  it("never enables pending, unspecified intranet, unsafe or in-development links", () => {
    const link: ResourceLink = {
      id: "test",
      label: "測試",
      labelEn: "Test",
      url: "https://tailscale.com/download",
      audience: "public",
      verification: "verified",
      sourceUrl: "https://tailscale.com/download",
    };
    expect(publicResourceUrl(link, "official")).toBe(link.url);
    expect(publicResourceUrl(link, "development")).toBeNull();
    expect(publicResourceUrl({ ...link, audience: "lab" }, "lab")).toBeNull();
    expect(
      publicResourceUrl({ ...link, verification: "pending" }, "official"),
    ).toBeNull();
    for (const url of [
      "#",
      "https://example.com/file.pdf",
      "javascript:alert(1)",
      "https://user:secret@tailscale.com/download",
      "https://127.0.0.1/private",
      "https://lab.ts.net/private",
    ]) {
      expect(publicResourceUrl({ ...link, url }, "official")).toBeNull();
    }
  });
  it("enables exactly the supplied private entries without claiming network verification", () => {
    for (const [id, href] of [
      ["paper-library", "http://100.114.33.20:8080/"],
      ["measurement", "http://100.114.33.20:8765/get"],
      ["log-viewer", "http://100.114.33.20:8765/get"],
    ]) {
      const r = softwareResources.find((r) => r.id === id)!;
      const link = [...r.downloadLinks, ...r.websiteLinks][0]!;
      expect(r.requiresVpn).toBe(true);
      expect(link.verification).toBe("provided");
      expect(publicResourceUrl(link, r.status)).toBe(href);
      for (const url of [
        "http://100.114.33.21:8765/get",
        "http://100.114.33.20:8765/other",
        "http://192.168.50.3:8080/",
        href + "?token=secret",
        "http://user:secret@100.114.33.20:8080/",
      ]) {
        expect(
          publicResourceUrl({ ...link, networkUrls: undefined, url }, r.status),
        ).toBeNull();
      }
      expect(
        publicResourceUrl({ ...link, verification: "pending" }, r.status),
      ).toBeNull();
      expect(publicResourceUrl(link, "development")).toBeNull();
    }
    expect(
      softwareResources.find((r) => r.id === "paper-library")!.downloadLinks,
    ).toEqual([]);
  });
  it("switches only the supplied paired lab addresses and keeps missing choices inactive", () => {
    const paper = softwareResources.find((r) => r.id === "paper-library")!;
    expect(publicResourceUrl(paper.websiteLinks[0]!, paper.status, "lab")).toBe(
      "http://192.168.50.2:8080/",
    );
    for (const id of ["measurement", "log-viewer"]) {
      const resource = softwareResources.find((r) => r.id === id)!;
      expect(
        publicResourceUrl(resource.downloadLinks[0]!, resource.status, "lab"),
      ).toBe("http://192.168.50.2:8765/get");
      expect(
        publicResourceUrl(resource.websiteLinks[0]!, resource.status, "lab"),
      ).toBe("http://192.168.50.2:8765/");
    }
    const mobile = softwareResources.find((r) => r.id === "measurement")!
      .noteLinks![0]!;
    expect(publicResourceUrl(mobile, "lab", "vpn")).toBe(
      "http://100.114.33.20:8765/m",
    );
    expect(publicResourceUrl(mobile, "lab", "lab")).toBe(
      "http://192.168.50.2:8765/m",
    );
    expect(
      findSoftwareResources(softwareResources, "手機", "official").map(
        (r) => r.id,
      ),
    ).toEqual(["measurement"]);
    for (const url of [
      null,
      "http://192.168.50.2:8765/get/setup",
      "http://192.168.50.3:8765/m",
      "http://100.114.33.20:8765/m?token=secret",
      "http://user:secret@192.168.50.2:8765/m",
    ])
      expect(
        publicResourceUrl(
          { ...mobile, networkUrls: { vpn: mobile.url, lab: url } },
          "lab",
          "lab",
        ),
      ).toBeNull();
    expect(
      publicResourceUrl(
        {
          ...mobile,
          url: null,
          networkUrls: { vpn: null, lab: "http://192.168.50.2:8765/m" },
        },
        "lab",
        "vpn",
      ),
    ).toBeNull();
    expect(
      publicResourceUrl(
        {
          ...mobile,
          url: null,
          networkUrls: { vpn: null, lab: "http://192.168.50.2:8765/m" },
        },
        "lab",
        "lab",
      ),
    ).toBe("http://192.168.50.2:8765/m");
    expect(publicResourceUrl(mobile, "development", "lab")).toBeNull();
    expect(JSON.stringify(softwareResources)).not.toContain("/get/setup");
    expect(
      softwareResources.filter((r) => r.noteLinks?.length).map((r) => r.id),
    ).toEqual(["measurement"]);
  });
  it("exposes four supplied local PDFs but rejects arbitrary local paths", () => {
    for (const id of [
      "tailscale",
      "paper-library",
      "measurement",
      "log-viewer",
    ]) {
      const r = softwareResources.find((r) => r.id === id)!;
      const link = r.pdfGuides[0]!;
      expect(publicResourceUrl(link, r.status)).toMatch(
        /^\/software-guides\/[a-z-]+\.pdf$/,
      );
      for (const url of [
        "/software-guides/unknown.pdf",
        "/software-guides/../secrets.pdf",
        "//example.com/guide.pdf",
      ])
        expect(
          publicResourceUrl({ ...link, networkUrls: undefined, url }, r.status),
        ).toBeNull();
    }
  });
});
