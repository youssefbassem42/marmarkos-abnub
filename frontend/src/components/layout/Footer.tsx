import { Link } from "react-router-dom";
import { MapPin, Mail, Facebook, Users } from "lucide-react";
import { useTranslation } from "react-i18next";

import { cn } from "@/lib/utils";
import logo from "@/assets/church-logo.png";

/** Where every quick link lands: a route of the platform, or the landing
   page carrying the anchor of a section that exists on it. Positional,
   in the same order as footer.quickItems in i18n. */
const linkTo = ["/", "/about-us", "/#ministries", "/#events", "/about-us"];

export function Footer() {
  const { t } = useTranslation("landing");
  const { t: tCommon } = useTranslation("common");
  const quickItems = t("footer.quickItems", {
    returnObjects: true,
  }) as readonly string[];
  const ministryItems = t("footer.ministryItems", {
    returnObjects: true,
  }) as readonly string[];

  return (
    <footer id="contact" className="bg-navy text-white">
      <div className="mx-auto grid max-w-7xl gap-10 px-5 py-14 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.2fr)_repeat(3,minmax(0,1fr))] lg:px-8">
        <div>
          {/*
            The logo is the way home: it leads to the landing page of
            the platform, like the logo of the header does.
          */}
          <Link
            to="/"
            aria-label={tCommon("backToLanding")}
            className="focus-ring inline-flex w-fit rounded-md"
          >
            <img
              src={logo}
              alt={tCommon("brand.logoAlt")}
              width={150}
              height={100}
              loading="lazy"
              className="h-[100px] w-[150px] object-contain brightness-0 invert"
            />
          </Link>
          <p className="font-arabic mt-3 w-fit text-lg font-bold">
            {tCommon("brand.name")}
          </p>
        </div>

        <nav aria-label={t("footer.quickLinks")}>
          <h2 className="text-sm font-extrabold uppercase tracking-[0.12em]">
            {t("footer.quickLinks")}
          </h2>
          <ul className="mt-4 space-y-2 text-sm text-white/75">
            {quickItems.map((label, i) => (
              <li key={label}>
                <Link
                  to={linkTo[i]}
                  className="focus-ring rounded-sm hover:text-mint"
                >
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <nav aria-label={t("footer.ministries")}>
          <h2 className="text-sm font-extrabold uppercase tracking-[0.12em]">
            {t("footer.ministries")}
          </h2>
          <ul className="mt-4 space-y-2 text-sm text-white/75">
            {ministryItems.map((label) => (
              <li key={label}>
                <Link
                  to="/#ministries"
                  className="focus-ring rounded-sm hover:text-mint"
                >
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div>
          <h2 className="text-sm font-extrabold uppercase tracking-[0.12em]">
            {t("footer.contactUs")}
          </h2>
          <ul className="mt-4 space-y-3 text-sm text-white/75">
            <li className="flex gap-3">
              <MapPin
                className="mt-0.5 h-4 w-4 shrink-0 text-mint"
                aria-hidden="true"
              />
              <span className="font-arabic">
                {t("footer.addressLine1")}
                <br />
                {t("footer.addressLine2")}
              </span>
            </li>
            <li className="flex items-center gap-3">
              <Mail className="h-4 w-4 shrink-0 text-mint" aria-hidden="true" />
              <a
                href="mailto:marmarkosabnub@gmail.com"
                className="focus-ring rounded-sm hover:text-mint"
              >
                marmarkosabnub@gmail.com
              </a>
            </li>
          </ul>
          <ul className="mt-5 flex gap-3">
            <li>
              <a
                href="https://www.facebook.com/marmarkos.abnub"
                target="_blank"
                rel="noopener noreferrer"
                aria-label={t("footer.social.account")}
                className="focus-ring grid h-9 w-9 place-items-center rounded-full bg-white/12 transition-colors hover:bg-mint"
              >
                <Facebook className="h-4 w-4" aria-hidden="true" />
              </a>
            </li>
            <li>
              <a
                href="https://www.facebook.com/share/g/1W86NCJfkF/"
                target="_blank"
                rel="noopener noreferrer"
                aria-label={t("footer.social.group")}
                className="focus-ring grid h-9 w-9 place-items-center rounded-full bg-white/12 transition-colors hover:bg-mint"
              >
                <Users className="h-4 w-4" aria-hidden="true" />
              </a>
            </li>
          </ul>
        </div>
      </div>

      <div className="border-t border-white/12">
        <div className="mx-auto flex max-w-7xl flex-col gap-2 px-5 py-5 text-xs text-white/65 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <p className="font-arabic">
            {t("footer.copyright", { year: new Date().getFullYear() })}
          </p>
        </div>
      </div>
    </footer>
  );
}
