import { faqs, testimonials } from '../data/catalog';
import { buildCollections, productsApi } from './api';

export const getProducts = async ({ collection, q, sort, limit } = {}) => {
  const { results } = await productsApi.getAll({ search: q, sort });
  let list = results;
  if (collection) list = list.filter((product) => product.category === collection);
  return limit ? list.slice(0, limit) : list;
};

export const getProduct = (id) => productsApi.getById(id);

export const getRelated = async (id, count = 4) => {
  const current = await productsApi.getById(id);
  const { results } = await productsApi.getAll();
  const others = results.filter((product) => product.id !== current.id);
  const sameCategory = others.filter((product) => product.category === current.category);
  return [...sameCategory, ...others.filter((product) => !sameCategory.includes(product))]
    .slice(0, count);
};

export const getCollections = async () => {
  const { results } = await productsApi.getAll();
  return buildCollections(results);
};

export const getCollection = (id) => productsApi.getCollectionById(id);
export const getFaqs = async () => faqs;
export const getTestimonials = async () => testimonials;
