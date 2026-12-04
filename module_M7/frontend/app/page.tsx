import { Footer } from "@/components/marketing/footer";
import { Hero } from "@/components/marketing/hero";
import { Navbar, SkipLink } from "@/components/marketing/navbar";
import { AiSection, Benefits, Features } from "@/components/marketing/sections";

export default function HomePage() {
  return (
    <>
      <SkipLink />
      <Navbar />
      <main id="contenu">
        <Hero />
        <Features />
        <AiSection />
        <Benefits />
      </main>
      <Footer />
    </>
  );
}
