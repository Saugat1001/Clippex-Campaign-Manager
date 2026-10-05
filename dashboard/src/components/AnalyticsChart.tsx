"use client";

import { LineChart, Line, XAxis, YAxis, CartesianGrid, ResponsiveContainer, Tooltip } from 'recharts';

export default function AnalyticsChart({ chartData }: { chartData: { name: string, value: number }[] }) {
  if (!chartData || chartData.length === 0 || chartData.every(d => d.value === 0)) {
    return (
      <div className="w-full h-full min-h-[300px] flex items-center justify-center">
        <p className="text-[#a1a1aa] text-sm">Not enough data to generate chart</p>
      </div>
    );
  }

  return (
    <div className="w-full h-full min-h-[300px] flex items-center justify-center">
      <ResponsiveContainer width="100%" height={300}>
        <LineChart
          data={chartData}
          margin={{ top: 20, right: 30, left: 20, bottom: 15 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#27272a" vertical={false} />
          <XAxis 
            dataKey="name" 
            stroke="#a1a1aa" 
            tick={{ fill: '#a1a1aa', fontSize: 12 }} 
            tickMargin={10}
            tickLine={false}
            axisLine={false}
            padding={{ left: 30, right: 30 }}
          />
          <YAxis 
            stroke="#a1a1aa" 
            tick={{ fill: '#a1a1aa', fontSize: 12 }} 
            tickMargin={10}
            tickLine={false}
            axisLine={false}
            tickFormatter={(value) => value >= 1000 ? `${(value/1000).toFixed(1)}k` : value}
          />
          <Tooltip 
            contentStyle={{ backgroundColor: '#09090b', borderColor: '#27272a', borderRadius: '12px' }}
            itemStyle={{ color: '#fafafa' }}
            cursor={{ stroke: '#27272a', strokeWidth: 2, strokeDasharray: '5 5' }}
            formatter={(value: any) => [Number(value).toLocaleString(), 'Total Views']}
          />
          <Line 
            type="monotone" 
            dataKey="value" 
            stroke="#fafafa" 
            strokeWidth={3}
            dot={{ fill: '#09090b', stroke: '#fafafa', strokeWidth: 2, r: 4 }}
            activeDot={{ fill: '#fafafa', stroke: '#09090b', strokeWidth: 2, r: 6 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
