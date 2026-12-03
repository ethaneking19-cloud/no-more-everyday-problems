/**
 * Amazon affiliate link manager.
 *
 * HOW TO EARN: paste your Amazon Associates tracking ID between the quotes
 * below (it looks like "yourname-20"), save, and every Amazon link on the site
 * is tagged automatically. Nothing else needs to change.
 *
 * Until a tag is set, links still work as normal Amazon search links - they
 * simply are not attributed to you.
 */
(function () {
  var AMAZON_TAG = "nomoreeveryda-20"; // Amazon Associates tracking ID
  var PLACEHOLDER = "your-tag-20";
  var STORAGE_KEY = "nmep_affiliate_tag";

  function activeTag() {
    var stored = null;
    try {
      stored = window.localStorage.getItem(STORAGE_KEY);
    } catch (err) {
      stored = null;
    }
    var tag = (stored || AMAZON_TAG || "").trim();
    if (!tag || tag === PLACEHOLDER) return "";
    return tag;
  }

  function tagLink(link) {
    var href = link.getAttribute("href");
    if (!href || href.indexOf("amazon.") === -1) return;

    var tag = activeTag();
    var url;
    try {
      url = new URL(href, window.location.href);
    } catch (err) {
      return;
    }

    url.searchParams.delete("tag");
    url.searchParams.delete("linkCode");
    url.searchParams.delete("linkId");
    if (tag) url.searchParams.set("tag", tag);

    link.setAttribute("href", url.toString());
    link.setAttribute("target", "_blank");
    link.setAttribute("rel", "sponsored noopener");
  }

  function formatAll() {
    var links = document.querySelectorAll('a[href*="amazon."]');
    Array.prototype.forEach.call(links, tagLink);
  }

  // Optional console helper: NMEP_Affiliate.setTag("yourname-20")
  window.NMEP_Affiliate = {
    getTag: activeTag,
    setTag: function (tag) {
      try {
        if (tag) window.localStorage.setItem(STORAGE_KEY, String(tag).trim());
        else window.localStorage.removeItem(STORAGE_KEY);
      } catch (err) {
        /* storage can be blocked; the hardcoded tag still applies */
      }
      formatAll();
    },
    formatAll: formatAll
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", formatAll);
  } else {
    formatAll();
  }
})();
