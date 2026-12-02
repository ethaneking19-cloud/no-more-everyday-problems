/**
 * Request entry point for the site.
 *
 * The site is static: every page, stylesheet and image is served from the
 * ASSETS binding. The only thing this script does is refuse to serve content
 * over plain http, which an assets-only deployment cannot do because static
 * assets are matched before a Worker would ever run.
 */
export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }

    return env.ASSETS.fetch(request);
  },
};
