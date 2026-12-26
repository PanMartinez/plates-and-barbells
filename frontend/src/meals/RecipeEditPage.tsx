import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { api, errorText, unwrap, type RecipeOut } from '../api/client'
import { moveBy, replaceAt, slugify } from '../plans/draft'
import { NumberField, TextField, Toggle } from '../ui/fields'
import {
  Alert,
  BackLink,
  BottomNav,
  Button,
  ConfirmButton,
  ListRow,
  PageTitle,
  PrimaryButton,
  SectionHeader,
} from '../ui/kit'
import { useRecipes } from './library'
import { amountText, finalizeRecipe, toRecipeDef, type RecipeDef } from './meals'
import { useMeals } from './store'

type Ingredient = NonNullable<RecipeDef['ingredients']>[number]

const NEW: RecipeDef = {
  id: 'recipe',
  name: '',
  minutes: 10,
  servings: 1,
  nutrition: { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 },
  ingredients: [],
  steps: [],
}

export default function RecipeEditPage() {
  const { recipeId = 'new' } = useParams()
  const copyOf = useSearchParams()[0].get('copy')
  const recipes = useRecipes()
  const existing = recipes.data?.find((r) => r.id === recipeId)
  const source = existing ?? recipes.data?.find((r) => r.id === copyOf)
  const isNew = recipeId === 'new'
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to="/meals/recipes">Recipes</BackLink>
      <PageTitle>Recipe</PageTitle>
      {recipes.isPending && <p>Loading…</p>}
      {recipes.isError && !recipes.data && (
        <Alert>Could not load the recipe. Check the connection.</Alert>
      )}
      {recipes.data &&
        (existing || isNew ? (
          <Form
            key={recipeId + (copyOf ?? '')}
            existing={existing}
            all={recipes.data}
            initial={
              source
                ? { ...toRecipeDef(source), name: existing ? source.name : `${source.name} (copy)` }
                : NEW
            }
          />
        ) : (
          <Alert>No such recipe.</Alert>
        ))}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}

function Form({
  existing,
  all,
  initial,
}: {
  existing?: RecipeOut
  all: RecipeOut[]
  initial: RecipeDef
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { plan } = useMeals()
  const [draft, setDraft] = useState(initial)
  const [open, setOpen] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const set = (part: Partial<RecipeDef>) => setDraft({ ...draft, ...part })
  const ingredients = draft.ingredients ?? []
  const known = all.flatMap((r) => r.ingredients)
  const names = [...new Set(known.map((i) => i.name))].sort()
  const units = [...new Set(known.map((i) => i.unit))].sort()
  const shopping = (plan?.shopping ?? []).map((i) => i.name)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await queryClient.invalidateQueries()
      navigate('/meals/recipes')
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  function save() {
    const body = finalizeRecipe(draft)
    void run(async () =>
      unwrap(
        existing
          ? await api.PUT('/recipes/{recipe_id}', {
              params: { path: { recipe_id: existing.id } },
              body,
            })
          : await api.POST('/recipes', { body: { ...body, id: slugify(body.name, 'recipe') } }),
      ),
    )
  }

  return (
    <>
      <TextField label="Name" value={draft.name} onChange={(name) => set({ name })} />
      <NumberField
        label="Minutes"
        max={1440}
        step={5}
        value={draft.minutes ?? 0}
        onChange={(minutes) => set({ minutes })}
      />
      <NumberField
        label="Servings it makes"
        min={1}
        max={50}
        value={draft.servings ?? 1}
        onChange={(servings) => set({ servings })}
      />

      <SectionHeader label="Per serving" />
      {(
        [
          ['kcal', 'Calories, kcal', 10],
          ['protein_g', 'Protein, g', 1],
          ['carbs_g', 'Carbs, g', 1],
          ['fat_g', 'Fat, g', 1],
        ] as const
      ).map(([key, label, step]) => (
        <NumberField
          key={key}
          label={label}
          decimal
          max={10000}
          step={step}
          value={draft.nutrition[key]}
          onChange={(value) => set({ nutrition: { ...draft.nutrition, [key]: value } })}
        />
      ))}

      <SectionHeader label="Ingredients, per serving" count={ingredients.length} />
      {ingredients.map((ing, i) =>
        open === i ? (
          <IngredientEditor
            key={i}
            value={ing}
            names={names}
            units={units}
            shopping={shopping}
            onChange={(part) =>
              set({ ingredients: replaceAt(ingredients, i, { ...ing, ...part }) })
            }
            onMove={(by) => {
              set({ ingredients: moveBy(ingredients, i, by) })
              setOpen(Math.min(ingredients.length - 1, Math.max(0, i + by)))
            }}
            onRemove={() => {
              set({ ingredients: ingredients.filter((_, j) => j !== i) })
              setOpen(null)
            }}
            onClose={() => setOpen(null)}
          />
        ) : (
          <ListRow
            key={i}
            status="pending"
            value={amountText(ing.amount, ing.unit)}
            onClick={() => setOpen(i)}
          >
            {ing.name || 'No name'}
          </ListRow>
        ),
      )}
      <Button
        onClick={() => {
          set({
            ingredients: [...ingredients, { name: '', amount: 100, unit: 'g', pantry: false }],
          })
          setOpen(ingredients.length)
        }}
      >
        + Add ingredient
      </Button>

      <TextField
        label="Steps, one per line"
        multiline
        rows={8}
        value={(draft.steps ?? []).join('\n')}
        onChange={(text) => set({ steps: text.split('\n') })}
      />

      {error && <Alert>{error}</Alert>}
      <PrimaryButton disabled={busy || !draft.name.trim()} onClick={save}>
        Save recipe
      </PrimaryButton>
      {existing && (
        <>
          <Button
            disabled={busy}
            onClick={() => navigate(`/meals/recipes/new?copy=${existing.id}`)}
          >
            Duplicate
          </Button>
          <ConfirmButton
            disabled={busy}
            question="Delete this recipe? This cannot be undone."
            confirm="Delete"
            onConfirm={() =>
              void run(async () => {
                const { error: failed, response } = await api.DELETE('/recipes/{recipe_id}', {
                  params: { path: { recipe_id: existing.id } },
                })
                if (!response.ok) unwrap({ error: failed ?? {}, response })
              })
            }
          >
            Delete recipe
          </ConfirmButton>
        </>
      )}
    </>
  )
}

function IngredientEditor({
  value,
  names,
  units,
  shopping,
  onChange,
  onMove,
  onRemove,
  onClose,
}: {
  value: Ingredient
  names: string[]
  units: string[]
  shopping: string[]
  onChange: (part: Partial<Ingredient>) => void
  onMove: (by: 1 | -1) => void
  onRemove: () => void
  onClose: () => void
}) {
  return (
    <section className="flex flex-col gap-3 border-2 border-signal p-3" aria-label="Ingredient">
      <TextField
        label="Ingredient"
        value={value.name}
        suggestions={names}
        onChange={(name) => onChange({ name })}
      />
      <NumberField
        label="Amount"
        decimal
        max={100000}
        step={['g', 'ml'].includes(value.unit) ? 10 : 1}
        value={value.amount}
        onChange={(amount) => onChange({ amount })}
      />
      <TextField
        label="Unit"
        value={value.unit}
        suggestions={units}
        onChange={(unit) => onChange({ unit })}
      />
      <TextField
        label="Bought as, if named differently"
        value={value.shopping_item}
        suggestions={shopping}
        onChange={(shopping_item) => onChange({ shopping_item })}
      />
      <TextField label="Note" value={value.note} onChange={(note) => onChange({ note })} />
      <Toggle value={value.pantry ?? false} onChange={(pantry) => onChange({ pantry })}>
        Usually at home
      </Toggle>
      <div className="flex gap-2">
        <Button onClick={() => onMove(-1)}>Up</Button>
        <Button onClick={() => onMove(1)}>Down</Button>
        <Button onClick={onRemove}>Remove</Button>
      </div>
      <Button onClick={onClose}>Close</Button>
    </section>
  )
}
