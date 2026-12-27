import { Cart, Order } from '../types';

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const;

interface SidebarProps {
  cart: Cart;
  orders: Order[];
  busy: boolean;
  groupInvite: string | null;
  weatherBusy: boolean;
  onEditCart: (dishId: string, quantity: number) => void;
  onReview: () => void;
  onOpenGroup: () => void;
  onWeather: () => void;
  onCancelOrder: (orderId: string) => void;
}

export function Sidebar({
  cart,
  orders,
  busy,
  groupInvite,
  weatherBusy,
  onEditCart,
  onReview,
  onOpenGroup,
  onWeather,
  onCancelOrder,
}: SidebarProps) {
  const itemCount = cart.items.reduce((sum, item) => sum + item.quantity, 0);
  const pct = cart.budget > 0 ? Math.min(100, Math.round((cart.total / cart.budget) * 100)) : 0;
  const barClass = cart.total > cart.budget ? 'over' : pct >= 85 ? 'near' : '';

  return (
    <aside>
      <section className="side-card">
        <div className="side-heading">
          <h2>Your cart</h2>
          <span id="cartCount" className="count">
            {itemCount}
          </span>
        </div>

        <div id="cartItems" className="cart-items">
          {cart.items.length === 0 ? (
            <div className="empty">Your cart is empty. Ask Genie for something delicious!</div>
          ) : (
            cart.items.map((item) => (
              <div key={item.id} className="cart-item">
                <strong>{item.name}</strong>
                <small>
                  {item.restaurant_name} · ₹{item.price} each
                </small>
                <div className="qty">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onEditCart(item.id, item.quantity - 1)}
                  >
                    −
                  </button>
                  <span>{item.quantity}</span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onEditCart(item.id, item.quantity + 1)}
                  >
                    +
                  </button>
                  <strong>₹{item.subtotal}</strong>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="total">
          <span>Total</span>
          <strong id="cartTotal">₹{cart.total}</strong>
        </div>

        {cart.items.length > 0 && (
          <div className="budget-bar-wrap">
            <div className="budget-bar-track">
              <div className={`budget-bar-fill ${barClass}`} style={{ width: `${pct}%` }} />
            </div>
            <div id="cartEta" className="muted" style={{ marginTop: 6 }}>
              {cart.eta_minutes} min ETA · {pct}% of ₹{cart.budget} budget
            </div>
          </div>
        )}

        <button
          id="review"
          type="button"
          className="primary wide"
          disabled={!cart.items.length || busy}
          onClick={onReview}
        >
          Review with Genie
        </button>

        <div className="side-actions">
          <button type="button" className="secondary" onClick={onOpenGroup}>
            {groupInvite ? '👥 Open group' : '👥 Group order'}
          </button>
          <button
            type="button"
            className="secondary"
            disabled={weatherBusy || busy}
            onClick={onWeather}
          >
            🌦 Meal ideas
          </button>
        </div>
      </section>

      <section className="side-card">
        <h2>Order activity</h2>
        <div id="orders" className="orders">
          {orders.length === 0 ? (
            <div className="empty">No orders yet.</div>
          ) : (
            orders.map((order) => {
              const cancelled = order.status === 'CANCELLED';
              const stageIdx = STAGES.indexOf(order.status as (typeof STAGES)[number]);
              return (
                <div key={order.order_id} className="order">
                  <div className="order-head">
                    <b>
                      #{order.order_id.slice(-8)} · ₹{order.total}
                    </b>
                    <span className={`status-badge ${cancelled ? 'cancelled' : ''}`}>
                      {order.status.replaceAll('_', ' ')}
                    </span>
                  </div>
                  <small>{order.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</small>
                  {!cancelled && (
                    <div className="stepper" aria-label={`Order status ${order.status}`}>
                      {STAGES.map((stage, i) => (
                        <div
                          key={stage}
                          className={`step-bar ${i <= stageIdx ? 'done' : ''}`}
                          title={stage.replaceAll('_', ' ')}
                        />
                      ))}
                    </div>
                  )}
                  {['PLACED', 'ACCEPTED'].includes(order.status) && (
                    <button
                      type="button"
                      className="secondary order-cancel"
                      onClick={() => onCancelOrder(order.order_id)}
                    >
                      Cancel order
                    </button>
                  )}
                </div>
              );
            })
          )}
        </div>
      </section>

      <section className="safety">
        <b>🛡 Protected in backend code</b>
        <p>
          Every diet, allergen, budget, and confirmation check runs transactionally on the server —
          not just in the AI prompt.
        </p>
        <div className="safety-tags">
          <span>Allergens</span>
          <span>Diet Lock</span>
          <span>&gt;₹2k Check</span>
          <span>No Injections</span>
        </div>
      </section>
    </aside>
  );
}
