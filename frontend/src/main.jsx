import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "bootstrap/dist/css/bootstrap.min.css";
import "./index.css";
import { AuthProvider } from "./auth";
import Layout from "./Layout";
import Login from "./pages/Login";
import Stores from "./pages/Stores";
import StoreForm from "./pages/StoreForm";
import Orders from "./pages/Orders";
import OrderDetail from "./pages/OrderDetail";
import Queue from "./pages/Queue";
import Catalog from "./pages/Catalog";
import Overview from "./pages/Overview";
import Settings from "./pages/Settings";
import TestLab from "./pages/TestLab";
import Checklist from "./pages/Checklist";
import Manual from "./pages/Manual";
import Dispatch from "./pages/Dispatch";
import LoadSheet from "./pages/LoadSheet";
import Insights from "./pages/Insights";
import Payments from "./pages/Payments";




ReactDOM.createRoot(document.getElementById("root")).render(
    <BrowserRouter>
        <AuthProvider>
            <Routes>
                <Route path="/login" element={<Login />} />
                <Route element={<Layout />}>
                    <Route path="/stores" element={<Stores />} />
                    <Route path="/stores/new" element={<StoreForm />} />
                    <Route path="/stores/:id" element={<StoreForm />} />
                    <Route path="/orders" element={<Orders />} />
                    <Route path="/orders/:id" element={<OrderDetail />} />
                    <Route path="/queue" element={<Queue />} />
                    <Route path="/catalog" element={<Catalog />} />
                    <Route path="/overview" element={<Overview />} />
                    <Route path="/settings" element={<Settings />} />
                    <Route path="/testlab" element={<TestLab />} />
                    <Route path="/checklist" element={<Checklist />} />
                    <Route path="/manual" element={<Manual />} />
                    <Route path="/dispatch" element={<Dispatch />} />
                    <Route path="/loadsheet" element={<LoadSheet />} />
                    <Route path="/insights" element={<Insights />} />
                    <Route path="/payments" element={<Payments />} />
                </Route>
                <Route path="*" element={<Navigate to="/stores" replace />} />
            </Routes>
        </AuthProvider>
    </BrowserRouter>
);