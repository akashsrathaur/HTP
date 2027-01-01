import { pages, Site } from "../Public";
export const dynamicParams = false;
export function generateStaticParams() {
  return Object.keys(pages).map((topic) => ({ topic }));
}
type Props = { params: Promise<{ topic: string }> };
export async function generateMetadata({ params }: Props) {
  return { title: pages[(await params).topic][0] + " · HTP" };
}
export default async function Topic({ params }: Props) {
  return <Site slug={(await params).topic} />;
}
