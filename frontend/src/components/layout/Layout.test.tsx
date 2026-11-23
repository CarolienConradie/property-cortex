/**
 * The attribution the data's licences require, on every page inside the layout.
 *
 * The wording is written out here rather than imported, so this checks the text
 * the licences ask for, not the component against itself.
 */
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import Layout from "./Layout";

// lib/api.ts reads window.location.origin as it loads, which Node has no
// window for. The sidebar only calls auth.logout from it, on a click.
vi.mock("@/lib/api", () => ({ auth: { logout: vi.fn() } }));

const html = () =>
  renderToStaticMarkup(
    <MemoryRouter>
      <Layout />
    </MemoryRouter>,
  );
// What a reader sees: the wording, without the markup around the licence link.
const text = () => html().replace(/<[^>]+>/g, "");

describe("every page credits the data it shows", () => {
  it("credits HM Land Registry, as the Open Government Licence requires", () => {
    expect(text()).toContain(
      "Contains HM Land Registry data © Crown copyright and database right 2026.",
    );
    expect(text()).toContain("This data is licensed under the Open Government Licence v3.0.");
  });

  it("credits the ONS postcode directory and the OS and Royal Mail data it is built from", () => {
    // ONS's required statements for postcode products, verbatim.
    expect(text()).toContain("Contains OS data © Crown copyright and database right 2026");
    expect(text()).toContain(
      "Contains Royal Mail data © Royal Mail copyright and database right 2026",
    );
    expect(text()).toContain(
      "Source: Office for National Statistics licensed under the Open Government Licence v.3.0",
    );
  });

  it("links the licence itself", () => {
    expect(html()).toContain(
      'href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"',
    );
  });
});
