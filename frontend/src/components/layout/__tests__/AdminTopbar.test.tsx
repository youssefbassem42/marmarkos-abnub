/**
 * The header of the administration.
 *
 * The administration is a corner of the platform: the header carries
 * the way back to the landing page, next to the bell and the theme.
 */

import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderPage } from "@/test/pageHarness";
import { AdminTopbar } from "@/components/layout/AdminTopbar";

describe("the header of the administration", () => {
  it("carries the way back to the landing page", () => {
    renderPage(<AdminTopbar backHref="/admin/dashboard" title="لوحة التحكم" />);

    const home = screen.getByRole("link", {
      name: "العودة إلى الصفحة الرئيسية",
    });
    expect(home).toHaveAttribute("href", "/");
  });
});
