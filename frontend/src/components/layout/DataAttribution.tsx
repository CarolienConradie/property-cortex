/**
 * The attribution the data's licences require, under every page that shows it.
 *
 * The app displays HM Land Registry prices on nearly every page and places every
 * address with the ONS Postcode Directory, and credited neither. The Open
 * Government Licence grants free re-use on conditions, and acknowledging the
 * source is the main one.
 *
 * The wording is each publisher's own. HM Land Registry's is in
 * docs/datasets/uk-land-registry-price-paid.md. The ONS's, for postcode
 * products, is at ons.gov.uk/methodology/geography/licences: the directory is
 * derived from Code-Point Open, so Ordnance Survey and Royal Mail are credited as
 * well as the ONS. Both years are the vintage loaded — Price Paid to June 2026,
 * ONSPD February 2026. OpenStreetMap is credited by the map's own attribution
 * control; see lib/basemap.ts.
 */
const OGL = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/";

function Licence({ children }: { children: string }) {
  return (
    <a href={OGL} target="_blank" rel="noreferrer" className="underline hover:text-surface-200">
      {children}
    </a>
  );
}

export default function DataAttribution() {
  return (
    <footer className="mt-12 space-y-1 border-t border-surface-800 pt-4 text-xs leading-relaxed text-surface-400">
      <p>
        Contains HM Land Registry data © Crown copyright and database right 2026. This data is
        licensed under the <Licence>Open Government Licence v3.0</Licence>.
      </p>
      <p>
        Contains OS data © Crown copyright and database right 2026 · Contains Royal Mail data ©
        Royal Mail copyright and database right 2026 · Source: Office for National Statistics
        licensed under the <Licence>Open Government Licence v.3.0</Licence>
      </p>
    </footer>
  );
}
