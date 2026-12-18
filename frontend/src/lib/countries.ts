// ISO 3166-1 alpha-2. Launch jurisdictions first; the full list can be generated from Intl.DisplayNames.
export const COUNTRIES: [string, string][] = [
  ["KE", "Kenya"], ["GB", "United Kingdom"], ["US", "United States"], ["DE", "Germany"], ["FR", "France"], ["IE", "Ireland"],
  ["NL", "Netherlands"], ["ES", "Spain"], ["IT", "Italy"], ["SE", "Sweden"], ["PL", "Poland"], ["BE", "Belgium"], ["PT", "Portugal"],
  ["BR", "Brazil"], ["CA", "Canada"], ["AU", "Australia"], ["NG", "Nigeria"], ["ZA", "South Africa"], ["UG", "Uganda"], ["TZ", "Tanzania"],
  ["IN", "India"], ["JP", "Japan"], ["NZ", "New Zealand"], ["MX", "Mexico"], ["NO", "Norway"], ["CH", "Switzerland"], ["AE", "United Arab Emirates"],
];

export const REGIONS: Record<string, [string, string][]> = {
  US: [["US-CA", "California"], ["US-NY", "New York"], ["US-TX", "Texas"], ["US-WA", "Washington"], ["US-OTHER", "Other state"]],
  CA: [["CA-QC", "Québec"], ["CA-ON", "Ontario"], ["CA-BC", "British Columbia"], ["CA-AB", "Alberta"], ["CA-OTHER", "Other province"]],
};

export function safeNext(next: string | null | undefined, fallback = "/app"): string {
  // Only same-site relative paths: prevents open redirects.
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  return next;
}
