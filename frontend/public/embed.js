/* Menu Control — put your menu on any website. Paste where it should appear:

     <script src="https://YOUR-MENU-CONTROL-ADDRESS/embed.js" data-menu="YOUR-MENU-ID"></script>

   Optional attributes:
     data-section="12"          one section only (its number, from the dashboard)
     data-featured="1"          just the featured items
     data-columns="1|2|3"       at most this many columns (default 3)
     data-descriptions="0"      hide item descriptions
     data-allergens="show"      a "Contains" line on each item
     data-allergens="filter"    …plus a picker that hides what a customer avoids
     data-heading="1"           your shop's name on top
     data-accent / data-primary / data-background / data-text="#RRGGBB"
     data-heading-font / data-body-font="playfair" (a font from the dashboard)
     data-transparent="1"       no background of its own
     data-max-height="900"      taller than this, it scrolls inside its box

   It drops an <iframe> in its own place and keeps it sized to the menu.
   It talks only to the Menu Control server it was loaded from, and only listens to
   that address. Plain ES5 on purpose: this runs on other people's
   websites, in whatever browser their customers have. */
(function () {
  var me = document.currentScript;
  if (!me || !me.src) return;
  var menuId = me.getAttribute('data-menu');
  if (!menuId) { if (window.console) console.warn('Menu Control: add data-menu="YOUR-MENU-ID" to the script tag.'); return; }
  var origin = new URL(me.src, window.location.href).origin;
  var map = {
    'data-section': 'section', 'data-featured': 'featured', 'data-columns': 'columns',
    'data-descriptions': 'descriptions', 'data-allergens': 'allergens', 'data-heading': 'heading',
    'data-accent': 'accent', 'data-primary': 'primary', 'data-background': 'background', 'data-text': 'text',
    'data-heading-font': 'heading_font', 'data-body-font': 'body_font', 'data-transparent': 'transparent'
  };
  var q = [];
  for (var attr in map) {
    var v = me.getAttribute(attr);
    if (v) q.push(map[attr] + '=' + encodeURIComponent(v));
  }
  var maxH = Number(me.getAttribute('data-max-height')) || 0;
  var eid = 'mb' + Math.random().toString(36).slice(2, 10);
  q.push('eid=' + eid);

  var frame = document.createElement('iframe');
  frame.src = origin + '/embed/menu/' + encodeURIComponent(menuId) + '?' + q.join('&');
  frame.title = 'Menu';
  frame.loading = 'lazy';
  frame.style.cssText = 'display:block;width:100%;border:0;min-height:160px;height:600px;background:transparent;color-scheme:normal;';
  frame.setAttribute('allowtransparency', 'true');
  me.parentNode.insertBefore(frame, me.nextSibling);

  window.addEventListener('message', function (e) {
    if (e.origin !== origin || !e.data || e.data.source !== 'menuboard-embed' || e.data.eid !== eid) return;
    var h = Number(e.data.height);
    if (!(h > 0 && h < 50000)) return;
    frame.style.height = Math.ceil(maxH && h > maxH ? maxH : h) + 'px';
  });
})();
