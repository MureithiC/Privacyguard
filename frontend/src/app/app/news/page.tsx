import { FindingsPage } from "@/components/findings-page";

export default function NewsPage() {
  return (
    <FindingsPage
      kind="news"
      title="News & Mentions"
      description="Articles and publications that mention you. Not every mention can or should be deleted: tell us what kind of content it is and we'll suggest the right request: correction, anonymisation or de-indexing."
    />
  );
}
