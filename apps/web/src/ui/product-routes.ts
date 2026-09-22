import { matchRoute } from './router';
import { productRoutePatterns } from './product-policy';
export { productRoutePatterns } from './product-policy';
export function isProductRoute(path: string): boolean {
  return productRoutePatterns.some(pattern => {
    const params=matchRoute(pattern,path);
    return params!==null && Object.values(params).every(value=>value.length>0 && !/[\\/]/.test(value) && value!=='.' && value!=='..');
  });
}
