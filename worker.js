/**
 * Request entry point for the site.
 *
 * The site is static: every page, stylesheet and image is served from the
 * ASSETS binding. This script does the two things an assets-only deployment
 * cannot: refuse to serve content over plain http, and keep every page on its
 * clean URL (/no-more-clutter, not /no-more-clutter.html) so there is only one
 * address per page for search engines to index.
 */
export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }

    if (url.pathname.endsWith(".html")) {
      url.pathname = url.pathname
        .replace(/\/index\.html$/, "/")
        .replace(/\.html$/, "");
      return Response.redirect(url.toString(), 301);
    }

    return env.ASSETS.fetch(request);
  },
};
