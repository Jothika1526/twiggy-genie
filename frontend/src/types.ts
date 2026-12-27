export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg';

export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'] as const;

export interface Profile {
  city: string;
  diet: Diet;
  allergens: string[];
  budget: number;
  address: string;
  lat?: number | null;
  lng?: number | null;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  restaurant_name: string;
  cuisine: string;
  eta_minutes: number;
}

export interface CartItem extends Dish {
  quantity: number;
  subtotal: number;
}

export interface Cart {
  items: CartItem[];
  total: number;
  currency: string;
  eta_minutes: number;
  budget: number;
  default_budget: number;
  extra_allergens: string[];
  request_diet: string | null;
  max_eta_minutes: number | null;
}

export interface Order {
  order_id: string;
  status: string;
  items: CartItem[];
  total: number;
  created_at: number;
  simulated?: boolean;
}

export interface ChoiceOption {
  dish_id: string;
  name: string;
  restaurant: string;
  price: number;
  quantity: number;
  total: number;
  eta_minutes: number;
  spice_level: number;
  rating: number;
  allergens: string[];
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
}

export interface ToolTraceEntry {
  tool: string;
  ok: boolean;
  error?: string;
}

export interface ChatUsage {
  provider: string;
  model?: string;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_usd?: number | null;
}

export interface ChatFinalEvent {
  type: 'final';
  reply: string;
  outcome: string;
  cart: Cart;
  trace: ToolTraceEntry[];
  usage: ChatUsage;
  latency_ms: number;
  options?: ChoiceOption[];
  order?: Order;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'bot';
  text: string;
  trace?: {
    summary: string;
    items: string[];
  };
  options?: ChoiceOption[];
  confirmation?: {
    outcome: 'preview' | 'high_total' | 'budget_approval';
    cartTotal: number;
  };
  active?: boolean;
}

export interface GroupView {
  items: { name: string; quantity: number; subtotal: number }[];
  total: number;
  budget: number;
  dishes: Dish[];
  is_owner: boolean;
}

export interface RecommendationContext {
  context: string;
  suggestion: string;
  city: string;
  weather: {
    status: string;
    temperature_c?: number;
    precipitation_mm?: number;
    weather_code?: number;
    source?: string;
  };
}
