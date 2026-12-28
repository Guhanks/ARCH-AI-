# Menu commands. Only this file talks to SketchUp.
require 'json'
require 'sketchup.rb'
Sketchup.require('aiea_checker/comparison')

module AIExteriorArchitect
  module Checker
    DICTIONARY = 'AIExteriorArchitect'.freeze
    KEYS = %w[component_id component_type source_id origin_type floor_id facade_id host_id].freeze
    CUBIC_INCH = 0.0254**3

    # SketchUp may show a group from another program as a group or as a component.
    def self.parts(model)
      model.entities.select do |e|
        e.is_a?(Sketchup::Group) || e.is_a?(Sketchup::ComponentInstance)
      end
    end

    def self.measure(part)
      solid = part.manifold?
      { id: part.get_attribute(DICTIONARY, 'component_id'), type: part.get_attribute(DICTIONARY, 'component_type'),
        solid: solid, volume: solid ? part.volume * CUBIC_INCH : nil }
    end

    def self.bounds(parts)
      box = Geom::BoundingBox.new
      parts.each { |p| box.add(p.bounds) }
      [box.min, box.max].map { |p| [p.x.to_m, p.y.to_m, p.z.to_m] }
    end

    def self.check
      model = Sketchup.active_model
      path = UI.openpanel('Choose data/components.json from the unpacked delivery package', nil, 'JSON|*.json||')
      return unless path

      record = JSON.parse(File.read(path, encoding: 'UTF-8'))
      parts = self.parts(model)
      result = Comparison.run(record, parts.map { |p| measure(p) }, parts.empty? ? nil : bounds(parts))
      result['sketchup_version'] = Sketchup.version
      result['model_id'] = record['model_id']
      report = File.join(File.dirname(path), 'sketchup_check.json')
      File.write(report, JSON.pretty_generate(result), encoding: 'UTF-8')
      UI.messagebox(summary(result, report))
    rescue JSON::ParserError, KeyError => e
      UI.messagebox("That file is not a component list from AI Exterior Architect. #{e.message}")
    end

    def self.summary(result, report)
      return "#{result['components']} components checked. No differences.\n\nReport: #{report}" if result['passed']

      shown = result['problems'].first(12).join("\n")
      more = result['problems'].length - 12
      shown += "\n... and #{more} more" if more > 0
      "#{result['problems'].length} difference(s):\n\n#{shown}\n\nReport: #{report}"
    end

    def self.details
      part = Sketchup.active_model.selection.first
      id = part && part.get_attribute(DICTIONARY, 'component_id')
      return UI.messagebox('Select one part of the building first.') unless id

      UI.messagebox(KEYS.map { |k| "#{k.tr('_', ' ')}: #{part.get_attribute(DICTIONARY, k)}" }.join("\n"))
    end

    unless file_loaded?(__FILE__)
      menu = UI.menu('Extensions').add_submenu('AI Exterior Architect')
      menu.add_item('Check against the package...') { check }
      menu.add_item('Show where the selected part comes from') { details }
      file_loaded(__FILE__)
    end
  end
end
