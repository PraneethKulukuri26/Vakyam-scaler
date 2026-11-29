import { Link } from "react-router-dom";
import { VakyamLogo } from "../illustrations/VakyamLogo";
import { Container } from "./Container";

const LINK = "hover:text-brand-600 transition-colors";

export function Footer() {
  return (
    <footer className="bg-white py-12 sm:py-14">
      <Container>
        <div className="grid grid-cols-1 gap-10 md:grid-cols-12">
          <div className="md:col-span-5">
            <Link to="/" className="inline-block">
              <VakyamLogo />
            </Link>
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-earth-600">
              Speak in your language and Vakyam writes it down: credit book,
              lists and forms for everyday India.
            </p>
            <p className="indic-script mt-3 text-sm font-medium text-brand-700">
              మాట్లాడండి · बोलिए · பேசுங்கள்
            </p>
          </div>

          <div className="grid grid-cols-2 gap-8 sm:grid-cols-3 md:col-span-7">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-earth-900">
                Product
              </h3>
              <ul className="mt-3 space-y-2.5 text-sm text-earth-600">
                <li>
                  <a href="/#features" className={LINK}>
                    Credit book
                  </a>
                </li>
                <li>
                  <a href="/#features" className={LINK}>
                    Lists
                  </a>
                </li>
                <li>
                  <a href="/#features" className={LINK}>
                    Forms
                  </a>
                </li>
              </ul>
            </div>
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-earth-900">
                Learn
              </h3>
              <ul className="mt-3 space-y-2.5 text-sm text-earth-600">
                <li>
                  <a href="/#how-it-works" className={LINK}>
                    How it works
                  </a>
                </li>
                <li>
                  <a href="/#languages" className={LINK}>
                    Languages
                  </a>
                </li>
                <li>
                  <a href="/#trust" className={LINK}>
                    Why trust it
                  </a>
                </li>
              </ul>
            </div>
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-earth-900">
                Account
              </h3>
              <ul className="mt-3 space-y-2.5 text-sm text-earth-600">
                <li>
                  <Link to="/login" className={LINK}>
                    Sign in / Start
                  </Link>
                </li>
                <li>
                  <Link to="/contact" className={LINK}>
                    Contact
                  </Link>
                </li>
                <li>
                  <Link to="/privacy" className={LINK}>
                    Privacy
                  </Link>
                </li>
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-start justify-between gap-3 border-t border-earth-200 pt-6 text-xs text-earth-500 sm:flex-row sm:items-center">
          <p>&copy; {new Date().getFullYear()} Vakyam</p>
          <div className="flex items-center gap-4">
            <Link to="/privacy" className="hover:text-earth-900">
              Privacy Policy
            </Link>
            <Link to="/terms" className="hover:text-earth-900">
              Terms of Use
            </Link>
          </div>
        </div>
      </Container>
    </footer>
  );
}
