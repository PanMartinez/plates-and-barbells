import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router'
import { setUnauthorizedHandler } from './api/client'
import LoginPage from './auth/LoginPage'
import { getToken } from './auth/token'
import AnswerPage from './claude/AnswerPage'
import ClaudePage from './claude/ClaudePage'
import HistoryPage from './history/HistoryPage'
import SessionPage from './history/SessionPage'
import MealPlanEditor from './meals/MealPlanEditor'
import MealPlansPage from './meals/MealPlansPage'
import MenuPage from './meals/MenuPage'
import RecipeEditPage from './meals/RecipeEditPage'
import RecipesPage from './meals/RecipesPage'
import ShoppingPage from './meals/ShoppingPage'
import PainsPage from './pains/PainsPage'
import ExerciseEditPage from './plans/ExerciseEditPage'
import ExercisesPage from './plans/ExercisesPage'
import ImportPage from './plans/ImportPage'
import LadderEditor from './plans/LadderEditor'
import PlanEditor from './plans/PlanEditor'
import PlanOverview from './plans/PlanOverview'
import PlansPage from './plans/PlansPage'
import ReviewPage from './plans/ReviewPage'
import RulesEditor from './plans/RulesEditor'
import WorkoutEditor from './plans/WorkoutEditor'
import SettingsPage from './SettingsPage'
import DonePage from './workout/DonePage'
import TargetsPage from './workout/TargetsPage'
import TodayPage from './workout/TodayPage'
import WorkoutPage from './workout/WorkoutPage'

export default function App() {
  const navigate = useNavigate()
  const [signedIn, setSignedIn] = useState(() => getToken() !== null)

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setSignedIn(false)
      navigate('/login')
    })
  }, [navigate])

  if (!signedIn) {
    return (
      <Routes>
        <Route path="*" element={<LoginPage onSignedIn={() => setSignedIn(true)} />} />
      </Routes>
    )
  }
  return (
    <Routes>
      <Route path="/" element={<TodayPage />} />
      <Route path="/workout" element={<WorkoutPage />} />
      <Route path="/done/:sessionId" element={<DonePage />} />
      <Route path="/targets/:templateId" element={<TargetsPage />} />
      <Route path="/history" element={<HistoryPage />} />
      <Route path="/history/:sessionId" element={<SessionPage />} />
      <Route path="/history/:sessionId/answer" element={<AnswerPage />} />
      <Route path="/pains" element={<PainsPage />} />
      <Route path="/plans" element={<PlansPage />} />
      <Route path="/plans/import" element={<ImportPage />} />
      <Route path="/plans/exercises" element={<ExercisesPage />} />
      <Route path="/plans/exercises/:exerciseId" element={<ExerciseEditPage />} />
      <Route path="/plans/:programId" element={<PlanEditor />}>
        <Route index element={<PlanOverview />} />
        <Route path="workouts/:index" element={<WorkoutEditor />} />
        <Route path="ladders/:index" element={<LadderEditor />} />
        <Route path="rules" element={<RulesEditor />} />
        <Route path="review" element={<ReviewPage />} />
      </Route>
      <Route path="/meals" element={<MenuPage />} />
      <Route path="/meals/shopping" element={<ShoppingPage />} />
      <Route path="/meals/plans" element={<MealPlansPage />} />
      <Route path="/meals/plans/:planId" element={<MealPlanEditor />} />
      <Route path="/meals/recipes" element={<RecipesPage />} />
      <Route path="/meals/recipes/:recipeId" element={<RecipeEditPage />} />
      <Route path="/settings" element={<SettingsPage onSignedOut={() => setSignedIn(false)} />} />
      <Route path="/settings/claude" element={<ClaudePage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
