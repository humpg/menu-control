// The menu in the shop's second language (Store.alt_language), for the
// website's language switch and a screen's language setting:
//   'primary'  as written
//   'alt'      second-language names and descriptions where there are any
//   'both'     as written, with the second-language name under each one
export function localize(menu, mode) {
  if (!mode || mode === 'primary' || !menu.store.alt_language) return menu;
  const swap = (x) => (mode === 'alt'
    ? { ...x, name: x.name_alt || x.name, description: x.description_alt || x.description }
    : { ...x, name_sub: x.name_alt && x.name_alt !== x.name ? x.name_alt : null });
  return { ...menu, sections: menu.sections.map((s) => ({ ...swap(s), items: s.items.map(swap) })) };
}

export function hasSecondLanguage(menu) {
  return !!menu.store.alt_language
    && menu.sections.some((s) => s.name_alt || s.items.some((i) => i.name_alt || i.description_alt));
}
