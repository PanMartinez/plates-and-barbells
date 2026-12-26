import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api, errorText, unwrap, type ShoppingItemOut } from '../api/client'
import { newId } from '../lib/id'
import { TextField, Toggle } from '../ui/fields'
import {
  Alert,
  Button,
  Choice,
  ConfirmButton,
  ListRow,
  PrimaryButton,
  SectionHeader,
} from '../ui/kit'
import Stepper from '../ui/Stepper'
import { amountText, bySection, menuNeeds, sameName } from './meals'
import { MealsScreen } from './parts'
import { NOT_SENT, allSent, findDuplicate, useMeals } from './store'

export default function ShoppingPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { query, plan, putItem, removeItem, clearTicks } = useMeals()
  const [editing, setEditing] = useState(false)
  const [open, setOpen] = useState<ShoppingItemOut | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const items = plan?.shopping ?? []
  const sections = bySection(items)

  async function rebuild() {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      if (!(await allSent())) return setError(NOT_SENT)
      unwrap(
        await api.POST('/meal-plans/{meal_plan_id}/shopping/rebuild', {
          params: { path: { meal_plan_id: plan!.id } },
        }),
      )
      await queryClient.invalidateQueries({ queryKey: ['meals'] })
      setMessage('Rebuilt from the menu. Items you added or edited were kept.')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const editor = open && (
    <ItemEditor
      key={open.id}
      item={open}
      items={items}
      onSave={(item) => {
        putItem(item)
        setOpen(null)
      }}
      onRemove={() => {
        removeItem(open.id)
        setOpen(null)
      }}
      onCancel={() => setOpen(null)}
    />
  )
  const isNew = open !== null && !items.some((i) => i.id === open.id)

  return (
    <MealsScreen title="Shopping">
      {query.isPending && <p>Loading…</p>}
      {query.isError && !plan && <Alert>Could not load the list. Check the connection.</Alert>}
      {query.data && !plan && (
        <>
          <p>The shopping list belongs to a meal plan. Create or import one first.</p>
          <Button onClick={() => navigate('/meals/plans')}>Meal plans</Button>
        </>
      )}
      {plan && (
        <>
          {items.length > 0 ? (
            <Choice
              selected={editing}
              onClick={() => {
                setEditing(!editing)
                setOpen(null)
              }}
            >
              {editing ? 'Tap an item to change it' : 'Edit items'}
            </Choice>
          ) : (
            <p>The list is empty.</p>
          )}
          {sections.map(([section, rows]) => (
            <section key={section}>
              <SectionHeader
                label={section}
                count={`${rows.filter((i) => i.checked).length}/${rows.length}`}
              />
              {rows.map((item) =>
                open?.id === item.id ? (
                  <div key={item.id} className="py-2">
                    {editor}
                  </div>
                ) : (
                  <ListRow
                    key={item.id}
                    status={item.checked ? 'done' : 'pending'}
                    value={amountText(item.amount, item.unit)}
                    onClick={() =>
                      editing ? setOpen(item) : putItem({ ...item, checked: !item.checked })
                    }
                  >
                    {item.name}
                    {item.note && <span className="block">{item.note}</span>}
                    {menuNeeds(item)
                      .filter((need) => need.short || !item.pantry)
                      .map((need) => (
                        <span
                          key={need.unit}
                          className={`block ${need.short ? 'text-signal' : ''}`}
                        >
                          Menu uses {amountText(need.amount, need.unit)}
                        </span>
                      ))}
                  </ListRow>
                ),
              )}
            </section>
          ))}

          {message && <p role="status">{message}</p>}
          {error && <Alert>{error}</Alert>}
          {isNew ? (
            editor
          ) : (
            <PrimaryButton
              onClick={() =>
                setOpen({
                  id: newId(),
                  name: '',
                  amount: null,
                  unit: null,
                  section: 'Other',
                  note: null,
                  pantry: false,
                  checked: false,
                  source: 'manual',
                  needed: [],
                })
              }
            >
              + Add item
            </PrimaryButton>
          )}
          <Button disabled={busy} onClick={() => void rebuild()}>
            Rebuild from menu
          </Button>
          {items.some((i) => i.checked) && (
            <ConfirmButton
              question="Untick everything for a new week?"
              confirm="Clear ticks"
              onConfirm={clearTicks}
            >
              Clear ticks
            </ConfirmButton>
          )}
        </>
      )}
    </MealsScreen>
  )
}

function ItemEditor({
  item,
  items,
  onSave,
  onRemove,
  onCancel,
}: {
  item: ShoppingItemOut
  items: ShoppingItemOut[]
  onSave: (item: ShoppingItemOut) => void
  onRemove: () => void
  onCancel: () => void
}) {
  const [draft, setDraft] = useState(item)
  const set = (part: Partial<ShoppingItemOut>) => setDraft({ ...draft, ...part })
  const isNew = !items.some((i) => i.id === item.id)
  const step = ['g', 'ml'].includes(draft.unit ?? '') ? 50 : 1
  const ready: ShoppingItemOut = {
    ...draft,
    name: draft.name.trim(),
    amount: draft.amount || null,
    unit: draft.unit?.trim() || null,
    section: draft.section.trim() || 'Other',
    note: draft.note?.trim() || null,
  }
  const duplicate = ready.name && findDuplicate(items, ready)
  const units = [...new Set(items.flatMap((i) => i.unit ?? []))]
  return (
    <div className="flex flex-col gap-3 border-2 border-signal p-3">
      <TextField label="Item" value={draft.name} onChange={(name) => set({ name })} />
      <div>
        <p>Amount</p>
        <div className="flex">
          <Stepper
            label="amount"
            decimal
            value={draft.amount}
            onChange={(amount) => set({ amount })}
            onStep={(d) => set({ amount: Math.max(0, (draft.amount ?? 0) + d * step) || null })}
          />
        </div>
      </div>
      {menuNeeds(draft).map((need) => (
        <Button key={need.unit} onClick={() => set({ amount: need.amount, unit: need.unit })}>
          Use what the menu needs: {amountText(need.amount, need.unit)}
        </Button>
      ))}
      <TextField
        label="Unit"
        placeholder="g, pc, jar…"
        value={draft.unit}
        suggestions={units}
        onChange={(unit) => set({ unit })}
      />
      <TextField
        label="Store section"
        value={draft.section}
        suggestions={bySection(items).map(([section]) => section)}
        onChange={(section) => set({ section })}
      />
      <TextField label="Note" value={draft.note} onChange={(note) => set({ note })} />
      <Toggle value={draft.pantry} onChange={(pantry) => set({ pantry })}>
        Usually at home
      </Toggle>
      {duplicate && <Alert>{duplicate.name} is already on the list.</Alert>}
      <PrimaryButton
        stripe={false}
        disabled={!ready.name || Boolean(duplicate)}
        onClick={() =>
          onSave(
            // The name leads to what the menu needs, so a new name has to be looked up again.
            sameName(ready.name, item.name) ? ready : { ...ready, needed: [] },
          )
        }
      >
        Save item
      </PrimaryButton>
      <div className="flex gap-2">
        {!isNew && <Button onClick={onRemove}>Remove</Button>}
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  )
}
