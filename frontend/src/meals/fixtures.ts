import type { MealPlanDetail, RecipeOut, ShoppingItemOut } from '../api/client'

export const oats: RecipeOut = {
  id: 'r-oats',
  key: 'oats',
  name: 'Skyr oats',
  minutes: 3,
  servings: 1,
  kcal: 690,
  protein_g: 46,
  carbs_g: 83,
  fat_g: 18,
  ingredients: [
    { name: 'Skyr', amount: 300, unit: 'g', note: null, pantry: false, shopping_item: null },
  ],
  steps: ['Pour.', 'Stir.'],
}

export const shoppingItem = (part: Partial<ShoppingItemOut> = {}): ShoppingItemOut => ({
  id: 'i-skyr',
  name: 'Skyr',
  amount: 2100,
  unit: 'g',
  section: 'Dairy',
  note: null,
  pantry: false,
  checked: false,
  source: 'manual',
  needed: [],
  ...part,
})

export const mealPlan = (part: Partial<MealPlanDetail> = {}): MealPlanDetail => ({
  id: 'p1',
  key: 'week',
  name: 'My week',
  description: null,
  is_active: true,
  target_kcal: 2650,
  target_protein_g: 175,
  target_carbs_g: null,
  target_fat_g: null,
  notes: [],
  menu: [
    { day: 'mon', slot: 'breakfast', recipe_id: 'r-oats', servings: 2 },
    { day: 'tue', slot: 'breakfast', recipe_id: 'r-oats', servings: 1 },
  ],
  recipes: [oats],
  shopping: [shoppingItem(), shoppingItem({ id: 'i-eggs', name: 'Eggs', amount: 20, unit: 'pc' })],
  prep_sessions: [],
  ...part,
})
