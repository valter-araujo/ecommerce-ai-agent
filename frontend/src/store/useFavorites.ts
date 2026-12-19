// «Favoritos»: the heart on each product, kept in the favorites collection (checkout_app).
// The list is read once per session; a tap changes the screen at once and goes back if Atlas refuses.
import { useCallback, useEffect, useMemo, useState } from "react";
import { type Favorite, type FavoriteList, favorites as favoritesApi, type Session } from "../api";
import type { Locale } from "../i18n";

/** What the toast tells after a tap: which product, which way, and the write in Atlas. */
export interface FavoriteChange {
  name: string;
  saved: boolean;
  write: string;
  ms: number;
}

/** Enough of a product to save it before Atlas answers. */
export interface FavoriteTarget {
  id: string;
  name: string;
  image: string;
  color: string | null;
}

const NO_LIST: FavoriteList = { favorites: [], atlas: { ms: 0, sources: [] } };

export function useFavorites(session: Session, locale: Locale, guest: boolean) {
  const [list, setList] = useState<FavoriteList>(NO_LIST);

  useEffect(() => {
    let current = true;
    if (guest) {
      setList(NO_LIST);
      return;
    }
    favoritesApi
      .list(session.session_id, locale)
      .then((mine) => current && setList(mine))
      .catch(() => current && setList(NO_LIST));
    return () => {
      current = false;
    };
  }, [session.session_id, locale, guest]);

  const saved = useMemo(() => new Set(list.favorites.map((favorite) => favorite.product_id)), [list]);
  const has = useCallback((productId: string) => saved.has(productId), [saved]);

  const setFavorites = (change: (rows: Favorite[]) => Favorite[]) =>
    setList((now) => ({ ...now, favorites: change(now.favorites) }));

  async function toggle(target: FavoriteTarget): Promise<FavoriteChange | null> {
    const wasSaved = saved.has(target.id);
    const before = list.favorites;
    const without = (rows: Favorite[]) => rows.filter((row) => row.product_id !== target.id);
    const draft: Favorite = { product_id: target.id, name: target.name, image: target.image, color: target.color, saved_at: new Date().toISOString() };
    setFavorites((rows) => (wasSaved ? without(rows) : [draft, ...without(rows)]));
    try {
      if (wasSaved) {
        const answer = await favoritesApi.remove(session.session_id, target.id, locale);
        return { name: target.name, saved: false, ...answer.atlas };
      }
      const answer = await favoritesApi.save(session.session_id, target.id, locale);
      setFavorites((rows) => rows.map((row) => (row.product_id === target.id ? answer.favorite : row)));
      return { name: target.name, saved: true, ...answer.atlas };
    } catch {
      setFavorites(() => before);
      return null;
    }
  }

  return { list: list.favorites, atlas: list.atlas, has, toggle };
}
